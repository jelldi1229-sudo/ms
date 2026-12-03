"""NBA possession-level Monte Carlo — 50,000 sims per game.
Usage:  python3 sim.py [model_dir]   (reads teams.json + slate.json, writes results.json)

teams.json : {ABBR: {off, de, pace, s3, p3, sft, tov, name, rec}}
   off/de = points per 100 possessions vs league avg (de > 0 = worse defense).
slate.json : {date, date_label, ..., games:[{away, home, id, kst, time, sit, note,
             unc:{team,p,d_off,d_de,ko,full}|null, unc2:[{team,p,d_off,d_de,ko,full}] (more GTD players, mixed in), mkt:[home_spread,total], grade, ctx, players, picks}]}
   sit = situational adj to HOME net rating per 100 (rest/B2B/travel; + favours home).
   adj = {TEAM: {off, de, tov, why}} lineup deltas for OUT players (backfill/lineup.py --apply), this game only.
   teams.json opp_s3/opp_p3 (teamstats.py): 3PA share allowed blended k=8, 3P% allowed regressed k=25 (mostly luck).
Game-script effects: shooting-form noise (shared + per team), 3PA-share variance, rubber band,
garbage time (|margin|>=18 mid-Q4), end-game foul strategy (1-6 pts, last minute), overtime.
Calibration: CAL=1.65 keeps sim mean margin == rating-implied margin, margin sd ~13, total sd ~20.
"""
import json, os, sys
import numpy as np

DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
N = int(os.environ.get("SIM_N", 50_000))   # 운영은 항상 5만 회 · 백테스트 탐색 때만 줄여서 씀
PRM = json.load(open(os.path.join(DIR, "params.json")))   # tunables, updated by the daily feedback loop
LG_ORTG = PRM["lg_ortg"]
HOME_EDGE = PRM["home_edge"]
FORM_ENV = PRM["form_env"]
RB = PRM["rb"]
FORM_IND = PRM["form_ind"]
CAL = PRM["cal"]
GARB_LEAD = PRM.get("garbage_lead", 18)
Q_RB = PRM.get("q_rb")   # per-quarter rubber band [Q1,Q2,Q3,Q4]; None = old single RB
QW = PRM.get("q_poss_w", [1.0, 1.0, 1.0, 1.0])   # possession share per quarter (sums to 4): Q4 runs slower (timeouts, fouls, bench) — learned from q_total_err
rng = np.random.default_rng(int(__import__('time').time()) % 2**31)
TEAMS = json.load(open(os.path.join(DIR, "teams.json")))
SLATE = json.load(open(os.path.join(DIR, "slate.json")))
LG_PACE = PRM.get("lg_pace", 100.5)
FT_PTS = np.array([0, 1, 2])
FT_P = np.array([0.08, 0.30, 0.62])


def poss_points(n_poss, ppp_target, t, form):
    """Vectorised points for arrays of possession counts.
    n_poss: int array (games,), ppp_target: float array (games,), form: multiplier."""
    games = n_poss.shape[0]
    max_n = int(n_poss.max())
    s3, s_ft, tov = t["s3"], t["sft"], t["tov"]
    s2 = 1.0 - s3 - s_ft - tov
    # base expected PPP with OREB second chances folded in (~+0.11)
    base_p2 = 0.545
    base = s3 * 3 * t["p3"] + s2 * 2 * base_p2 + s_ft * (FT_P @ FT_PTS) + 0.11
    k = (ppp_target * form) / base  # scale make probs
    p3 = np.clip(t["p3"] * k, 0.05, 0.75)
    p2 = np.clip(base_p2 * k, 0.05, 0.90)
    u = rng.random((games, max_n))
    kind = np.select([u < s3, u < s3 + s2, u < s3 + s2 + s_ft], [3, 2, 1], 0)
    m = rng.random((games, max_n))
    pts = np.where(kind == 3, np.where(m < p3[:, None], 3, 0), 0)
    pts = pts + np.where(kind == 2, np.where(m < p2[:, None], 2, 0), 0)
    ftv = rng.choice(FT_PTS, size=(games, max_n), p=FT_P)
    pts = pts + np.where(kind == 1, ftv, 0)
    # offensive rebound putbacks (~11% of misses -> 2 pts at 55%)
    miss = (kind >= 2) & (pts == 0)
    orb = miss & (rng.random((games, max_n)) < 0.11 / 0.45)
    pts = pts + np.where(orb & (rng.random((games, max_n)) < 0.55), 2, 0)
    mask = np.arange(max_n)[None, :] < n_poss[:, None]
    return (pts * mask).sum(axis=1)


FAC = PRM.get("factors", {})
CUR = {"factors": {}}          # set per game before run(): {"home": {...}, "away": {...}}

def fatigue(f, team):
    """Fatigue load (0 = normal). Inputs from slate factors; nothing here is a fixed verdict —
    each load turns into a DISTRIBUTION of effects below, sized and signed by learned coefficients."""
    if not f: return 0.0
    F = 1.0 * bool(f.get("b2b")) + 0.5 * bool(f.get("three_in_four")) + 0.15 * abs(f.get("tz", 0)) \
        + 0.25 * f.get("heavy_min", 0) - (0.3 if f.get("rest", 1) >= 3 else 0.0)
    F -= 0.15 * TEAMS[team].get("depth", 0.0) * (F > 0)      # deep benches absorb fatigue
    return F

def matchup(t, opp):
    """Shot profile vs this opponent: own 3PA share / 3P% blended with what the opponent allows (league avg if unknown)."""
    t = dict(t)
    if "opp_s3" in opp: t["s3"] = round(0.5 * t["s3"] + 0.5 * opp["opp_s3"], 4)
    if "opp_p3" in opp: t["p3"] = round(t["p3"] + 0.5 * (opp["opp_p3"] - FAC.get("lg_p3", 0.36)), 4)
    return t

def factor_draws(team, opp, F):
    """Per-simulation random effects (per 100 poss): own offense, own defense (points allowed), pace.
    Defensive fatigue is scaled by how 3-heavy the OPPONENT is (tired closeouts hurt more vs shooters)."""
    if F == 0: return 0.0, 0.0, 0.0
    o = rng.normal(FAC.get("off_mu", -0.6) * F, FAC.get("off_sd", 0.8) * abs(F), N)
    d = rng.normal(FAC.get("def_mu", 0.9) * F * (1 + 2.0 * (opp["s3"] - 0.38)), FAC.get("def_sd", 1.0) * abs(F), N)
    p = rng.normal(FAC.get("pace_mu", 0.0) * F, FAC.get("pace_sd", 1.0) * abs(F), N)
    return o, d, p

def simulate(away, home, sit_adj, unc=()):
    A0, H0 = TEAMS[away], TEAMS[home]
    A, H = matchup(A0, H0), matchup(H0, A0)
    pace = (A["pace"] + H["pace"]) - LG_PACE + PRM.get("pace_bias", 0.0)   # 11/3: 시즌 누적 실측 대비 페이스 편향(ens/pace_bias.py, 수축)
    game_pace = rng.normal(pace, 3.5, N)
    Fh, Fa = fatigue(CUR["factors"].get("home"), home), fatigue(CUR["factors"].get("away"), away)
    oh, dh, ph = factor_draws(H, A, Fh); oa, da, pa_ = factor_draws(A, H, Fa)
    game_pace = game_pace + ph + pa_
    ppp_h = (LG_ORTG + CAL * (H["off"] + A["de"] + HOME_EDGE + sit_adj / 2)) / 100
    ppp_a = (LG_ORTG + CAL * (A["off"] + H["de"] - HOME_EDGE - sit_adj / 2)) / 100
    ppp_h = ppp_h + CAL * (oh + da) / 100      # home offense fatigue + away defensive fatigue
    ppp_a = ppp_a + CAL * (oa + dh) / 100
    MX = PRM.get("margin_extra_sd", 0.0)
    if MX and CURG.get("fm", 1.0) != 1.0:   # 11/3 경기별 분산: 목표 마진 SD = 기본 SD × fm (sdf.py)
        S0 = PRM.get("margin_sd_base", 15.4); MX = float(np.sqrt(max(0.0, MX ** 2 + S0 ** 2 * (CURG["fm"] ** 2 - 1))))
    if MX:   # 11/1 분산 보정: 시뮬 마진 SD(14.3)가 실제(15~15.8)보다 작아 큰 격차 확률 과신 → 경기별 '진짜 팀 강도 불확실성'을 공통 충격으로 추가(홈 +, 원정 −, 토탈 불변)
        ms = rng.normal(0.0, MX, N) / (2.0 * np.maximum(game_pace, 80.0))
        ppp_h = ppp_h + ms; ppp_a = ppp_a - ms
    for team, p, d_off, d_de in unc:
        if d_off is None or d_de is None: continue   # 11/3: 이번 시즌 기록 없는 선수(루키 GTD) → 영향 미계산
        out_ = rng.random(N) < p
        sign = 1 if team == home else -1
        if team == home:
            ppp_h = ppp_h + np.where(out_, CAL * d_off / 100, 0); ppp_a = ppp_a + np.where(out_, CAL * d_de / 100, 0)
        else:
            ppp_a = ppp_a + np.where(out_, CAL * d_off / 100, 0); ppp_h = ppp_h + np.where(out_, CAL * d_de / 100, 0)
    implied = ((H["off"] + A["de"] + HOME_EDGE + sit_adj / 2) - (A["off"] + H["de"] - HOME_EDGE - sit_adj / 2)) * pace / 100
    env = rng.normal(0.0, FORM_ENV, N)                      # shared environment (refs, rims, whistle)
    # 3PA-heavy teams get wider shooting-night variance
    form_h = 1.0 + env + rng.normal(0.0, FORM_IND * (1 + 1.5 * (H["s3"] - 0.38)), N)
    form_a = 1.0 + env + rng.normal(0.0, FORM_IND * (1 + 1.5 * (A["s3"] - 0.38)), N)

    qh = np.zeros((N, 4)); qa = np.zeros((N, 4))
    def rb(m, q=1):
        # rubber band: leader relaxes / trailer presses (capped at +-20 pts of lead).
        # 2026-10-28: per-quarter strength Q_RB (params.q_rb) from this season's 54-game quarter regression — the next quarter's
        # margin moves only -0.06 per point of lead in Q2-Q3 and -0.18 in Q4 (garbage time included). The old single RB 0.006
        # (~-0.34/pt) shrank every blowout, so the model's margins were ~28% smaller than the market's and big underdog spreads
        # looked like value (CHI +14, SAC +18.5 both lost by 25+). Each quarter's margin effect is about -57*rb per point.
        k = Q_RB[q] if Q_RB else RB
        m = np.clip(m, -20, 20)
        return 1 - k * m, 1 + k * m

    for q in range(4):
        if q < 3:
            m_now = qh[:, :q].sum(1) - qa[:, :q].sum(1)
            rh, ra = rb(m_now, q)
            n = np.maximum(1, np.rint(game_pace / 4 * QW[q] + rng.normal(0, 0.8, N))).astype(int)
            qh[:, q] = poss_points(n, ppp_h * rh, H, form_h)
            qa[:, q] = poss_points(n, ppp_a * ra, A, form_a)
        else:
            # first ~half of Q4
            m_now = qh[:, :3].sum(1) - qa[:, :3].sum(1)
            rh, ra = rb(m_now, 3)
            n1 = np.maximum(1, np.rint(game_pace / 8 * QW[3] + rng.normal(0, 0.6, N))).astype(int)
            h1 = poss_points(n1, ppp_h * rh, H, form_h)
            a1 = poss_points(n1, ppp_a * ra, A, form_a)
            margin = qh[:, :3].sum(1) + h1 - (qa[:, :3].sum(1) + a1)
            garbage = np.abs(margin) >= GARB_LEAD
            pace_mult = np.where(garbage, 1.04, 1.0)
            n2 = np.maximum(1, np.rint(game_pace / 8 * QW[3] * pace_mult + rng.normal(0, 0.6, N))).astype(int)
            lead_h = margin > 0
            rh, ra = rb(margin, 3)
            adj_h = np.where(garbage, np.where(lead_h, 0.95, 1.01), rh)
            adj_a = np.where(garbage, np.where(~lead_h, 0.95, 1.01), ra)
            h2 = poss_points(n2, ppp_h * adj_h, H, form_h)
            a2 = poss_points(n2, ppp_a * adj_a, A, form_a)
            qh[:, 3] = h1 + h2
            qa[:, 3] = a1 + a2
            # end-game foul strategy: trailing by 1-6 with ~1 min left
            m = qh.sum(1) - qa.sum(1)
            close = (np.abs(m) >= 1) & (np.abs(m) <= 6)
            cycles = np.where(close, rng.integers(2, 5, N), 0)
            for c in range(4):
                act = cycles > c
                lead_is_h = (qh.sum(1) - qa.sum(1)) > 0
                ft = rng.binomial(2, 0.78, N)
                tr3 = np.where(rng.random(N) < 0.36, 3, np.where(rng.random(N) < 0.15, 2, 0))
                qh[:, 3] += np.where(act & lead_is_h, ft, np.where(act & ~lead_is_h, tr3, 0))
                qa[:, 3] += np.where(act & ~lead_is_h, ft, np.where(act & lead_is_h, tr3, 0))
    th, ta = qh.sum(1), qa.sum(1)
    # overtime(s)
    for _ in range(3):
        tied = th == ta
        if not tied.any():
            break
        n = np.maximum(1, np.rint(game_pace * 5 / 48 + rng.normal(0, 0.6, N))).astype(int)
        oh = poss_points(n, ppp_h, H, form_h)
        oa = poss_points(n, ppp_a, A, form_a)
        th = th + np.where(tied, oh, 0)
        ta = ta + np.where(tied, oa, 0)
    still = th == ta  # resolve rare triple-OT ties by coin flip
    th = th + np.where(still & (rng.random(N) < 0.5), 1, 0)
    ta = ta + np.where(still & (th == ta), 1, 0)
    return th, ta, qh, qa


def hist(arr):
    v, c = np.unique(arr.astype(int), return_counts=True)
    return {int(a): int(b) for a, b in zip(v, c)}



DEB = PRM.get("debias") or {}; CURMKT = {"m": None, "t": None}; CURG = {"fm": 1.0}
import sdf as _sdf
def debias(th, ta):
    """모델의 압축 습관 제거: 시뮬 점수를 시장 라인 기준 고정량만큼 이동(소수부는 확률적 반올림)."""
    if not DEB.get("on") or CURMKT["m"] is None: return th, ta
    dm = (1 - DEB["m_b"]) * CURMKT["m"] - DEB["m_a"]; dt = (1 - DEB["t_b"]) * CURMKT["t"] - DEB["t_a"]
    # 11/1 시장 앵커: 라인이 움직인 경기는 결장 보정을 끄는(LW=0) 대신 남은 모델-시장 갭 중 moved_pull 비율을 추가로 시장 쪽으로 당김.
    # 32경기: 모델-시장 갭이 실제 결과와 무관(β -0.7±0.8), 라인 이동 22경기 마진 MAE 모델 13.0 → 시장 쪽 0.75 당김 12.0. 토탈은 건드리지 않음.
    if CURMKT.get("moved") and PRM.get("moved_pull", 0.0):
        dm += PRM["moved_pull"] * (CURMKT["m"] - float((th - ta).mean()) - dm)
    dh, da = (dt + dm) / 2, (dt - dm) / 2
    def sh(x, d):
        f = np.floor(d); return x + int(f) + (rng.random(x.shape) < (d - f)).astype(x.dtype)
    return sh(th, dh), sh(ta, da)

def run(away, home, sit, unc):
    th, ta, qh, qa = simulate(away, home, sit, unc)
    th0, ta0 = th.copy(), ta.copy(); th, ta = debias(th, ta)
    # 보정 이동량을 쿼터에도 나눠 반영(쿼터 합 = 정규시간 득점 유지): 샘플별 정수 이동을 4쿼터에 고르게, 나머지는 무작위 쿼터
    def spread_q(q, d):
        q = q.copy(); base = np.floor_divide(d, 4); q += base[:, None]; rem = d - 4 * base
        for j in range(3):
            idx = rng.integers(0, 4, size=len(d)); add = rem > j
            q[np.arange(len(d))[add], idx[add]] += 1
        return q
    qh = spread_q(qh, (th - th0).astype(int)); qa = spread_q(qa, (ta - ta0).astype(int))
    ot_h = th - qh.sum(1); ot_a = ta - qa.sum(1)
    margin = th - ta; total = th + ta
    r = dict(raw_m=float((th0 - ta0).mean()), raw_t=float((th0 + ta0).mean()), home_win=float((margin > 0).mean()),
             home_pts=float(th.mean()), away_pts=float(ta.mean()),
             blowout_rate=float((np.abs(margin) >= GARB_LEAD).mean()),
             ot_rate=float(((qh.sum(1) - qa.sum(1)) == 0).mean()),
             q_totals=[float((qh[:, i] + qa[:, i]).mean()) for i in range(4)],
             q_margins=[float((qh[:, i] - qa[:, i]).mean()) for i in range(4)])
    H = {}
    H["full_m"] = hist(margin); H["full_t"] = hist(total)
    H["h1_m"] = hist(qh[:, :2].sum(1) - qa[:, :2].sum(1)); H["h1_t"] = hist(qh[:, :2].sum(1) + qa[:, :2].sum(1))
    h2h = qh[:, 2:].sum(1) + ot_h; h2a = qa[:, 2:].sum(1) + ot_a
    H["h2_m"] = hist(h2h - h2a); H["h2_t"] = hist(h2h + h2a)
    for i in range(4):
        H[f"q{i+1}_m"] = hist(qh[:, i] - qa[:, i]); H[f"q{i+1}_t"] = hist(qh[:, i] + qa[:, i])
    H["tt_h"] = hist(th); H["tt_a"] = hist(ta)
    r["hist"] = H
    S = dict(full_m=margin, full_t=total, h1_m=qh[:, :2].sum(1) - qa[:, :2].sum(1), h1_t=qh[:, :2].sum(1) + qa[:, :2].sum(1),
             h2_m=h2h - h2a, h2_t=h2h + h2a, tt_h=th, tt_a=ta)
    for i in range(4):
        S[f"q{i+1}_m"] = qh[:, i] - qa[:, i]; S[f"q{i+1}_t"] = qh[:, i] + qa[:, i]
    r["_samples"] = {k: v.astype(np.int16) for k, v in S.items()}
    return r


def cover(h, f):
    t = sum(h.values()); return sum(v for k, v in h.items() if f(int(k))) / t

SAMPLES = {}
out = []
for gm in SLATE["games"]:
    away, home, sit = gm["away"], gm["home"], gm.get("sit", 0.0)
    for t in (away, home):
        if t not in TEAMS: sys.exit(f"teams.json missing {t} — add ratings first")
    _mk = gm.get("mkt") or [None, None]; _nol = _mk[0] is None or _mk[1] is None     # 11/3: 라인 미게시 경기 — 시장 앵커·디바이어스 없이 순수 시뮬
    CUR["factors"] = gm.get("factors", {}); CURMKT["m"] = None if _nol else -_mk[0]; CURMKT["t"] = None if _nol else _mk[1]
    CURG["fm"] = _sdf.factor(gm["home"], gm["away"], 0.0 if _mk[0] is None else _mk[0], SLATE.get("date", "9999")); gm["sd_f"] = CURG["fm"]
    # lineup adjustments for OUT players (backfill/lineup.py --apply): applied to this game only, restored below
    BASE = {t: dict(TEAMS[t]) for t in (away, home)}
    # 10/31 복기: 결장 보정이 시장에 이미 반영된 뉴스를 한 번 더 깎아 4팀 중 3팀이 보정보다 +10점 이상 더 득점(IND·ORL·MIN) → 이중 반영.
    # 라인이 시가에서 움직였으면(핸디 ≥move_pts 또는 토탈 ≥tot_move_pts) 결장 보정 0, 안 움직였으면 lineup_w_free(기본 0.5)만 반영.
    _op = gm.get("open") or [None, None]
    _moved = (_op[0] is not None and _mk[0] is not None and abs(_mk[0] - _op[0]) >= PRM.get("move_pts", 1)) or (_op[1] is not None and _mk[1] is not None and abs(_mk[1] - _op[1]) >= PRM.get("tot_move_pts", 1.5))
    LW = 0.0 if _moved else PRM.get("lineup_w_free", 0.5)
    CURMKT["moved"] = bool(_moved)
    # 11/6 DPM 전환: DPM 결장 보정(src=dpm)은 시장 마감 라인이 이동 여부와 무관하게 ~1:1 반영 → 가중 lineup_w_dpm(1.0) 고정(research/dpm_val).
    _dpm = any((ad or {}).get("src") == "dpm" for ad in (gm.get("adj") or {}).values()) or any((u or {}).get("src") == "dpm" for u in [gm.get("unc")] + list(gm.get("unc2") or []))
    if _dpm: LW = PRM.get("lineup_w_dpm", 1.0)
    LWU = LW   # 11/1: 의문 선수(unc/unc2)에도 같은 가중 — 확정 결장(adj)은 라인 이동 시 0 인데 의문일 때만 전액 반영돼 SAC@MEM 에서 결장 확정 후 모델이 오히려 MEM 쪽으로 간 불연속 제거
    for t, ad in (gm.get("adj") or {}).items():
        if t in BASE:
            TEAMS[t] = dict(TEAMS[t], off=TEAMS[t]["off"] + LW * ad.get("off", 0.0), de=TEAMS[t]["de"] + LW * ad.get("de", 0.0),
                            tov=round(min(0.2, max(0.08, TEAMS[t]["tov"] + LW * ad.get("tov", 0.0))), 4))
    Fh, Fa = fatigue(CUR["factors"].get("home"), home), fatigue(CUR["factors"].get("away"), away)
    A, Hm = matchup(TEAMS[away], TEAMS[home]), matchup(TEAMS[home], TEAMS[away])
    # live page gets mean factor effects folded into off/de/pace (it has no factor model of its own)
    A = dict(A, off=round(A["off"] + FAC.get("off_mu", -0.6) * Fa, 2), de=round(A["de"] + FAC.get("def_mu", 0.9) * Fa * (1 + 2 * (Hm["s3"] - .38)), 2),
             pace=round(A["pace"] + FAC.get("pace_mu", 0.0) * Fa, 2))
    Hm = dict(Hm, off=round(Hm["off"] + FAC.get("off_mu", -0.6) * Fh, 2), de=round(Hm["de"] + FAC.get("def_mu", 0.9) * Fh * (1 + 2 * (A["s3"] - .38)), 2),
              pace=round(Hm["pace"] + FAC.get("pace_mu", 0.0) * Fh, 2))
    tags = []
    for side, f, F in (("home", CUR["factors"].get("home") or {}, Fh), ("away", CUR["factors"].get("away") or {}, Fa)):
        if f.get("b2b"): tags.append(f"{side}_b2b")
        if f.get("rest", 1) >= 3: tags.append(f"{side}_rest3")
        if f.get("heavy_min", 0) >= 2: tags.append(f"{side}_heavy")
    if abs(TEAMS[home]["pace"] - TEAMS[away]["pace"]) >= 2.5: tags.append("pace_gap")
    if abs(TEAMS[home]["s3"] - TEAMS[away]["s3"]) >= 0.06: tags.append("3pt_gap")
    if gm.get("unc"): tags.append("unc_player")
    if gm.get("adj"): tags.append("lineup_adj" if LW else "lineup_adj0")
    pace = A["pace"] + Hm["pace"] - LG_PACE + PRM.get("pace_bias", 0.0)
    keep = ("off", "de", "pace", "s3", "p3", "sft", "tov")
    params = dict(pace=pace, cal=CAL, lg=LG_ORTG, home_edge=HOME_EDGE, sit=sit, rb=RB,
                  form_ind=FORM_IND, form_env=FORM_ENV, qw=QW,
                  teams={away: {k: A[k] for k in keep}, home: {k: Hm[k] for k in keep}})
    g = dict(away=away, home=home, params=params, scen={})
    u = gm.get("unc")
    # extra game-time decisions (unc2: [{team,p,d_off,d_de,ko,full}]) are mixed INSIDE every scenario with their own
    # independent out-probability; only the primary 'unc' gets the in/out toggle on the pages.
    ex = [(x["team"], x["p"] * LWU, x["d_off"], x["d_de"]) for x in (gm.get("unc2") or []) if x.get("d_off") is not None and x.get("d_de") is not None]
    for t_, p_, do_, dd_ in ex:   # live page has no mixture: fold the expected effect into its team params
        tgt, opp_ = (params["teams"][t_], params["teams"][away if t_ == home else home])
        tgt["off"] = round(tgt["off"] + p_ * do_, 2); opp_["de"] = round(opp_["de"] + p_ * dd_, 2)
    if ex: tags.append("unc_multi")
    if u:
        g["scen"]["in"] = run(away, home, sit, [(u["team"], 0.0, u["d_off"], u["d_de"])] + ex)
        g["scen"]["out"] = run(away, home, sit, [(u["team"], 1.0, u["d_off"], u["d_de"])] + ex)
    else:
        g["scen"]["in"] = run(away, home, sit, ex)
    # 11/1 4차: 라이브 페이지 사전값을 시장 라인에 맞춘다(시뮬 원시 평균은 시장보다 압축 → 뒤진 페이버릿 승률 3~7%p 과소, 3,772경기 대조)
    params["anchor"] = None if _nol else dict(m=round(-gm["mkt"][0] - g["scen"]["in"]["raw_m"], 2), t=round(gm["mkt"][1] - g["scen"]["in"]["raw_t"], 2))
    # joint samples (mixture over the uncertain player) for same-game combo probabilities
    si = g["scen"]["in"].pop("_samples")
    if u:
        so = g["scen"]["out"].pop("_samples"); pick = rng.random(N) < u["p"] * LWU
        mixed = {k: np.where(pick, so[k], si[k]) for k in si}
    else:
        mixed = si
    SAMPLES.update({f"{away}{home}|{k}": v for k, v in mixed.items()})
    # mixed summary vs market for writing picks
    p = u["p"] * LWU if u else 0.0
    def mixp(f, key):
        a = cover(g["scen"]["in"]["hist"][key], f)
        return a if not u else a * (1 - p) + cover(g["scen"]["out"]["hist"][key], f) * p
    sp, tot = gm["mkt"] if not _nol else (round(-float(mixed["full_m"].mean()) * 2) / 2, round(float(mixed["full_t"].mean()) * 2) / 2)   # 라인 미게시: 모델 자체 숫자로 출력만
    hc = mixp(lambda x: x + sp > 0, "full_m"); ac = mixp(lambda x: x + sp < 0, "full_m")
    ov = mixp(lambda x: x > tot, "full_t"); un = mixp(lambda x: x < tot, "full_t")
    hw = mixp(lambda x: x > 0, "full_m")
    print(f"{away}@{home}: {home} win {hw:.1%} | {home} {sp:+} cover {hc/(hc+ac):.1%} / {away} {-sp:+} {ac/(hc+ac):.1%}"
          f" | O{tot} {ov/(ov+un):.1%} U {un/(ov+un):.1%}")
    gm["model"] = dict(home_win=round(float(hw), 4), margin_mean=round(float(mixed["full_m"].mean()), 2), total_mean=round(float(mixed["full_t"].mean()), 2),
                       home_pts=round(float(mixed["tt_h"].mean()), 2), away_pts=round(float(mixed["tt_a"].mean()), 2), pace=round(pace, 2), pace_bias=PRM.get("pace_bias", 0.0), sd_f=CURG.get("fm", 1.0),
                       ppp_home=round((LG_ORTG + CAL * (Hm["off"] + A["de"] + HOME_EDGE + sit / 2)) / 100, 4),
                       ppp_away=round((LG_ORTG + CAL * (A["off"] + Hm["de"] - HOME_EDGE - sit / 2)) / 100, 4),
                       q_totals=[round(float(mixed[f"q{i}_t"].mean()), 2) for i in range(1, 5)],
                       fatigue={"home": round(Fh, 2), "away": round(Fa, 2)}, tags=tags,
                       debias=({"dm": round((1 - DEB["m_b"]) * CURMKT["m"] - DEB["m_a"], 2), "dt": round((1 - DEB["t_b"]) * CURMKT["t"] - DEB["t_a"], 2)} if DEB.get("on") and not _nol else None), no_line=_nol)
    out.append(g)
    TEAMS.update(BASE)

with open(os.path.join(DIR, "results.json"), "w") as f:
    json.dump(out, f, separators=(",", ":"))
np.savez_compressed(os.path.join(DIR, "samples.npz"), **SAMPLES)
with open(os.path.join(DIR, "slate.json"), "w") as f:      # slate keeps the model summary so tomorrow's grading can compare
    json.dump(SLATE, f, ensure_ascii=False, indent=1)
print("wrote results.json, samples.npz")
