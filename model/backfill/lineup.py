"""[11/6] 결장 영향은 DPM(databallr, ../data_dpm/)으로 계산 — --old 면 예전 박스스코어식.
Lineup-weighted team adjustments for players who are OUT (and per-player impact for GTD -> slate 'unc').
python3 lineup.py [--apply ../slate.json] [--skip TEAM:Player,...]
Reads players.json (players.py output). Baseline = season-to-date boxes, which include each player for
share*5 of team floor time; removing him moves the team toward replacement level by that much.
Per on-court impact (points per 100 team possessions):
  off  = usg * (pts_per_play[shrunk 6 g toward league] - repl_ppp) + 0.3 * (ast_per100 - 4.0)
  de   = -0.6 * (stl+blk per100 - 2.2)              (negative = he made the defense better)
  tov  = (tov per100 - 0.13*usg)/100                 (fraction of possessions)
Team delta when he is out = -share*5 * impact (off/tov), +share*5*(-de) for defense; capped at +-6 per team.
--apply writes gm["adj"] = {TEAM: {"off","de","tov","why"}} into the slate (sim.py applies it) and fills
missing d_off/d_de of gm["unc"] and gm["unc2"][] from the GTD player's impact. Players already priced into teams.json can be
skipped with --skip (e.g. long-term absences the hand rating already discounts)."""
import json, sys
args = sys.argv[1:]; opt = lambda k, v: args[args.index(k) + 1] if k in args else v
P = json.load(open("players.json")); PALL = json.load(open("players_all.json")) if __import__("os").path.exists("players_all.json") else {}; OVR = json.load(open("status_override.json")) if __import__("os").path.exists("status_override.json") else {}   # RotoWire/notes cross-check: ESPN status coded Out but the report says questionable
LAST = json.load(open("last_team.json")) if __import__("os").path.exists("last_team.json") else {}   # 지난 시즌 마지막 소속(이적생 판별)
SKIP = set(x.strip() for x in opt("--skip", "").split(",") if x.strip())
rows = [p for t in P.values() for p in t["players"] if p["g"] and p["min"] >= 10]
# 2026-11-06 DPM 전환(research/dpm_val): 시장 마감 핸디 ~ 결장차 회귀에서 (DPM−(−2))×분/48 이 계수 1.03(잔차 SD 2.48→1.52),
# 기존 박스스코어식은 0.53(전액 반영 시 약 2배 과대)·1.74. 두 개 같이 넣으면 기존식 0.14±0.08 → DPM 으로 교체.
# 마감 라인은 라인 이동 여부와 무관하게 DPM 결장을 ~1:1 반영(움직임 1.10, 안 움직임 1.02) → sim 은 DPM 보정을 가중 lineup_w_dpm(1.0)으로 항상 적용.
# 토탈: 시장은 결장 선수 공격(ODPM)만 반영(−1.5±0.4), 수비(DDPM)는 ~0 → 토탈 효과는 공격 몫만, 수비 가치는 마진에만 들어가도록 off/de 를 나눈다.
import glob as _g, unicodedata as _u, re as _re, os as _os
def _norm(n):
    n = _u.normalize("NFKD", n).encode("ascii", "ignore").decode().lower(); n = _re.sub(r"[.'’]", "", n)
    return _re.sub(r"\s+", " ", _re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", n)).strip()
DPM, DPM_FILE = {}, None
_fs = sorted(_g.glob("../data_dpm/dpm_*.txt"))
if _fs and "--old" not in args:
    DPM_FILE = _fs[-1]
    for _l in open(DPM_FILE, encoding="utf-8"):
        if _l.startswith("#") or not _l.strip(): continue
        _n, _t, _gp, _mn, _d, _o, _de = _l.strip().split("|"); DPM[_norm(_n)] = (float(_d), float(_o), float(_de))
R_DPM, R_ODPM, RK_DPM, RK_ODPM = -2.0, -1.0, -1.0, -0.5   # 대체 선수 DPM/ODPM, DPM 없는 신인 가정값
CAL = json.load(open("../params.json"))["cal"]
if DPM_FILE:
    _age = (__import__("time").time() - _os.path.getmtime(DPM_FILE)) / 86400
    print(f"DPM {DPM_FILE} ({len(DPM)}명, {_age:.1f}일 전)" + ("  ⚠ 7일 넘음 — databallr 갱신 필요" if _age > 7 else ""))
def dpm_impact(name, mpg_w):
    """mpg_w = 반영 가중 × 경기당 출전/48. 반환: 팀 off/de 변화(레이팅 단위 = 점/100 ÷ CAL), 마진·토탈(점/100)."""
    d = DPM.get(_norm(name)); dp, o = (d[0], d[1]) if d else (RK_DPM, RK_ODPM)
    M = -(dp - R_DPM) * mpg_w; T = -(o - R_ODPM) * mpg_w          # 팀 마진·경기 토탈 변화(100포세션당)
    return {"off": (M + T) / 2 / CAL, "de": (T - M) / 2 / CAL, "M": M, "T": T, "dpm": dp, "o": o, "known": bool(d)}

def plays(p): return (p["pts"] / (2 * p["ts"])) + p["tov"] if p.get("ts") else None   # FGA+.44FTA from TS, + TOV
tp = sum(p["pts"] * p["g"] for p in rows); pl = sum((plays(p) or 0) * p["g"] for p in rows)
LG_PPP = tp / pl if pl else 1.03; REPL = LG_PPP - 0.08
def sppp(p):
    pp = plays(p); ppp = p["pts"] / pp if pp else REPL
    return (ppp * p["g"] + LG_PPP * 6) / (p["g"] + 6)   # shrink efficiency toward league (6-game prior): 1-2 hot games != star
BURDEN = 0.03   # 남은 선수가 사용률을 더 떠안을 때 효율 하락(포세션당)
def team_repl(team, players):
    """2026-11-02 수정(LAC@GSW 복기): 빠진 선수 몫을 '리그 대체 수준'(LG−0.08)이 아니라 실제로 뛰는 선수들의 사용률 가중 효율 − 부담 으로 채운다.
    예전엔 커리 결장 = 공격 −4.1(반영 −2.2)로 렌데보그(19.8점·USG 26%)·포지엠스키가 공을 넘겨받는 걸 무시했다. 10/31 복기에서도 결장 보정 팀 4곳 중 3곳이 모델보다 +10~14점 더 득점(과대 감점)."""
    av = [q for q in players if q["g"] >= 2 and q["min"] >= 10 and q.get("usg") and (OVR.get(f"{team}:{q['name']}") or q.get("status") or "").lower() not in ("out", "doubtful")]
    wsum = sum(q["usg"] * q["min"] for q in av)
    if not wsum: return REPL
    r = sum(sppp(q) * q["usg"] * q["min"] for q in av) / wsum - BURDEN
    return max(LG_PPP - 0.10, min(LG_PPP + 0.02, r))
def impact(p, poss_g, repl=None):
    if not p.get("usg") or not p["min"] or not poss_g: return None
    repl = REPL if repl is None else repl
    on = p["min"] / 48 * poss_g                       # team possessions he is on the floor per game
    ppp = sppp(p)
    off = p["usg"] / 100 * (ppp - repl) * 100 + 0.3 * (p["ast"] / on * 100 - 4.0)
    de = -0.6 * ((p["stl"] + p["blk"]) / on * 100 - 2.2)
    tov = (p["tov"] / on * 100 - 0.13 * p["usg"]) / 100
    return {"off": round(off, 2), "de": round(de, 2), "tov": round(tov, 4)}
out = {}
for t, X in P.items():
    tm = X["team"]; adj = {"off": 0.0, "de": 0.0, "tov": 0.0, "why": [], "gtd": []}; RT = team_repl(t, X["players"]); adj["repl"] = round(RT, 3)
    for p in (PALL.get(t) or X["players"]):
        st = (OVR.get(f"{t}:{p['name']}") or p.get("status") or "").lower(); im = impact(p, tm.get("poss_g"), RT)
        if DPM and p.get("min") and st in ("out", "day-to-day", "questionable", "doubtful") and f"{t}:{p['name']}" not in SKIP:
            sg = p.get("share_g") or p["share"]; tg = p.get("tg") or 0; played = (p["g"] / tg) if tg else 1.0
            rho = 1 - 0.85 ** min(tg, 10) * 0.95 ** max(0, tg - 10); mover = bool(LAST) and LAST.get(p["name"]) != t
            w = sg * (rho * played if mover else (1 - rho) + rho * played) * 5
            di = dpm_impact(p["name"], w)
            if st == "out":
                adj["off"] += di["off"]; adj["de"] += di["de"]
                adj["why"].append(f"{p['name']} 결장(출전시간 비중 {round(sg*100)}%, 반영 {round(w/5*100)}%{', 이적생' if mover else ''}, DPM {di['dpm']:+.1f}{'' if di['known'] else '(신인 가정)'} · 공격 {di['o']:+.1f}) → 공격 {di['off']*CAL:+.1f} · 수비 {di['de']*CAL:+.1f} (마진 {di['M']:+.1f}·토탈 {di['T']:+.1f}/100포세션)")
            else:
                adj["gtd"].append({"name": p["name"], "status": p["status"] or st, "d_off": round(di["off"], 2), "d_de": round(di["de"], 2), "src": "dpm"})
            continue
        if DPM: continue
        if not im: continue
        # 10/31 버그 수정: share(시즌 총 출전시간 비중)는 이미 빠진 경기만큼 희석됨 → 뛸 때 기준 비중(share_g)을 쓰고,
        # 팀 레이팅에 이번 시즌 데이터가 섞인 만큼(rho = tg/(tg+20))만 '이미 반영된 결장'을 빼준다.
        # 10/31 2차: rho = 레이팅 중 이번 시즌 데이터 비중 ≈ 시장 끌기 누적(10경기 전 하루 15%, 이후 5%). 지난 시즌 사전값엔 그 팀 선수만 들어 있다.
        #   기존 선수: 레이팅 속 그 선수 몫 = (1−rho) + rho×(뛴 경기 비율) → 결장 시 그만큼 뺀다.
        #   이적생(지난 시즌 다른 팀): 사전값에 없음 → 몫 = rho×(뛴 경기 비율)만 (예전엔 전부 빼서 이중 감점).
        sg = p.get("share_g") or p["share"]; tg = p.get("tg") or 0; played = (p["g"] / tg) if tg else 1.0
        rho = 1 - 0.85 ** min(tg, 10) * 0.95 ** max(0, tg - 10)
        mover = bool(LAST) and LAST.get(p["name"]) != t   # 다른 팀이었거나 지난 시즌 기록 없음(신인) → 사전값에 없던 선수
        w = sg * (rho * played if mover else (1 - rho) + rho * played) * 5
        if st == "out" and f"{t}:{p['name']}" not in SKIP:
            adj["off"] -= w * im["off"]; adj["de"] -= w * im["de"]; adj["tov"] -= w * im["tov"]
            adj["why"].append(f"{p['name']} 결장(뛸 때 출전시간 비중 {round(sg*100)}%, 반영 {round(w/5*100)}%{', 이적생' if mover else ''}, USG {p['usg']}%, TS {round((p['ts'] or 0)*100,1)}%) → 공격 {-w*im['off']:+.1f} · 수비 {-w*im['de']:+.1f}")
        elif st in ("day-to-day", "questionable", "doubtful"):
            adj["gtd"].append({"name": p["name"], "status": p["status"] or st, "d_off": round(-w * im["off"], 2), "d_de": round(-w * im["de"], 2)})
    for k, c in (("off", 6), ("de", 6)): adj[k] = round(max(-c, min(c, adj[k])), 2)
    adj["tov"] = round(max(-0.02, min(0.02, adj["tov"])), 4)
    out[t] = adj
json.dump({"lg_ppp": round(LG_PPP, 3), "repl": round(REPL, 3), "src": "dpm" if DPM else "box", "dpm_file": DPM_FILE, "teams": out}, open("lineup.json", "w"), ensure_ascii=False, indent=1)
print(f"league pts/play {LG_PPP:.3f} repl {REPL:.3f}")
SL = opt("--apply", None)
sl = json.load(open(SL)) if SL else (json.load(open("../slate.json")) if __import__("os").path.exists("../slate.json") else {"games": []})
for g in sl["games"]:
    for t in (g["away"], g["home"]):
        a = out.get(t)
        if a and (a["why"] or a["gtd"]): print(g["away"] + "@" + g["home"], t, {k: a[k] for k in ("off", "de", "tov")}, a["why"], [x["name"] + " " + x["status"] for x in a["gtd"]])
if SL:
    for g in sl["games"]:
        g["adj"] = {t: {**{k: out[t][k] for k in ("off", "de", "tov", "why")}, "src": "dpm" if DPM else "box"} for t in (g["away"], g["home"]) if t in out and out[t]["why"]}
        for u in ([g["unc"]] if g.get("unc") else []) + list(g.get("unc2") or []):
            if u.get("d_off") is None or u.get("d_de") is None:
                m = next((x for x in out.get(u["team"], {}).get("gtd", []) if x["name"] in (u.get("full") or u.get("ko") or "")), None)
                if m: u["d_off"], u["d_de"] = m["d_off"], m["d_de"]; u["src"] = m.get("src", "box")
    json.dump(sl, open(SL, "w"), ensure_ascii=False, indent=1); print("applied adj to", SL)
