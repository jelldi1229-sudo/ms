"""경기 전 모델 백테스트 — 지난 경기를 '그날 아침 레이팅'으로 다시 예측해서 채점한다.
시작 상태: model/bt/teams_start.json (미국 11/07 경기까지 반영된 레이팅). 그 뒤 하루씩:
  ① 그날 경기 슬레이트(마감 라인) → ② 결장 = 그날 실제로 안 뛴 선수(lineup.py DPM 보정) → ③ sim.py
  → ④ 예측 기록 → ⑤ 그날 결과로 레이팅 일일 갱신(daily_update 와 같은 식) → 다음 날
한계: 결장은 결과로 알게 된 정보, 선수 시즌 기록은 현재 값(미래 정보 일부). 모델끼리 비교·편향 확인용.
python3 pipeline/backtest.py [--set key=value ...] [--n 50000] [--out model/bt/bt_log.json] [--quiet]"""
import json, os, sys, glob, shutil, subprocess, datetime as dt
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, BACK, load, save

args = sys.argv[1:]
def opt(k, v=None): return args[args.index(k) + 1] if k in args else v
SETS = [args[i + 1] for i, a in enumerate(args) if a == "--set"]
NSIM = opt("--n", "50000"); OUT = opt("--out", os.path.join(MODEL, "bt", "bt_log.json")); QUIET = "--quiet" in args
WD = os.path.join(MODEL, "bt", "work"); os.makedirs(WD, exist_ok=True)
P = load(os.path.join(MODEL, "params.json"))
for kv in SETS:
    k, v = kv.split("="); P[k] = json.loads(v)
save(os.path.join(WD, "params.json"), P)
T = load(os.path.join(MODEL, "bt", "teams_start.json"))
cur_teams = load(os.path.join(MODEL, "teams.json"))
for t, v in T.items():   # 3점 허용 프로필 등 레이팅 외 필드는 현재 값(teamstats) 사용
    for k in ("opp_s3", "opp_p3"):
        if k in cur_teams.get(t, {}) and k not in v: v[k] = cur_teams[t][k]
S = load(os.path.join(BACK, "dbdocs/meta_schedule.json"))["games"]
DOC = {}
for f in glob.glob(os.path.join(BACK, "docs/*.json")):
    d = json.load(open(f)); DOC[d["id"]] = d
PL = load(os.path.join(BACK, "players.json"))
usd = lambda s: (dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date()
kst = lambda s: dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ") + dt.timedelta(hours=9)
closed = sorted([g for g in S if g.get("status") == "closed"], key=lambda g: g["start"])
START = dt.date(2026, 11, 8)
days = sorted({usd(g["start"]) for g in closed if usd(g["start"]) >= START})
CAL, LG, HE, LP = P["cal"], P["lg_ortg"], P["home_edge"], P.get("lg_pace", 100.5)
NA = P.get("nudge_alpha", 0.03); PB = P.get("pace_bias", 0.0)
cap = lambda x, c: max(-c, min(c, x))

def market_pull(upto):
    G = [g for g in closed if usd(g["start"]) <= upto and (g.get("lines") or {}).get("close", {}).get("spread") is not None]
    teams = sorted({g["home"] for g in G} | {g["away"] for g in G}); ix = {t: i for i, t in enumerate(teams)}
    X = np.zeros((len(G), len(teams) + 1)); y = np.zeros(len(G))
    for k, g in enumerate(G):
        X[k, ix[g["home"]]] = 1; X[k, ix[g["away"]]] = -1; X[k, -1] = 1; y[k] = -g["lines"]["close"]["spread"]
    R = np.eye(len(teams) + 1); R[-1, -1] = 0
    beta = np.linalg.solve(X.T @ X + R, X.T @ y); r = beta[:-1] - beta[:-1].mean()
    n = {t: sum(1 for g in G if t in (g["home"], g["away"])) for t in teams}
    unit = P.get("margin_unit", 0.88) * LP / 100
    mean_s = np.mean([unit * (v["off"] - v["de"]) for v in T.values()])
    for t in teams:
        if t not in T: continue
        s = unit * (T[t]["off"] - T[t]["de"]) - mean_s; gap = float(r[ix[t]]) - s
        w = P.get("mkt_w_early", 0.15) if n[t] < P.get("mkt_early_games", 10) else P.get("mkt_w", 0.05)
        d = w * gap / unit
        T[t]["off"] = round(T[t]["off"] + d / 2, 2); T[t]["de"] = round(T[t]["de"] - d / 2, 2)
def update_day(day):
    for g in [x for x in closed if usd(x["start"]) == day]:
        b = DOC.get(g["id"]); h, a = g["home"], g["away"]
        if not b or h not in T or a not in T: continue
        ts = b["ts"]; poss = (ts[h]["poss"] + ts[a]["poss"]) / 2
        if not poss: continue
        H, A = T[h], T[a]
        eh = 100 * ts[h]["pts"] / poss - (LG + CAL * (H["off"] + A["de"] + HE))
        ea = 100 * ts[a]["pts"] / poss - (LG + CAL * (A["off"] + H["de"] - HE))
        dh = cap(NA * eh / CAL / 2, 0.4); da = cap(NA * ea / CAL / 2, 0.4)
        for t, k, d in ((h, "off", dh), (a, "de", dh), (a, "off", da), (h, "de", da)):
            if abs(d) >= 0.01: T[t][k] = round(T[t][k] + d, 2)
        n = len(b.get("periods", {})); pace_obs = poss * 48 / (48 + 5 * max(0, n - 4))
        pe = pace_obs - (H["pace"] + A["pace"] - LP + PB)
        for t in (h, a): T[t]["pace"] = round(T[t]["pace"] + 0.10 * pe / 2, 2)
    market_pull(day)
def factors(t, g):
    d = usd(g["start"]); prev = [x for x in closed if t in (x["home"], x["away"]) and usd(x["start"]) < d]
    if not prev: return dict(b2b=False, three_in_four=False, tz=0, heavy_min=0, rest=3)
    p = prev[-1]; rest = (d - usd(p["start"])).days - 1
    n4 = sum(1 for x in prev if (d - usd(x["start"])).days <= 3) + 1
    box = DOC.get(p["id"]); heavy = sum(1 for pl in (box.get("ps") or {}).get(t, []) if (pl.get("min") or 0) >= 38) if box else 0
    return dict(b2b=rest == 0, three_in_four=n4 >= 3, tz=0, heavy_min=heavy, rest=rest)

ovr_path = os.path.join(BACK, "status_override.json"); ovr_bak = open(ovr_path, "rb").read() if os.path.exists(ovr_path) else None
log = []
try:
    for day in days:
        G = [g for g in closed if usd(g["start"]) == day and g["home"] in T and g["away"] in T and DOC.get(g["id"])]
        G = [g for g in G if (g.get("lines") or {}).get("close", {}).get("spread") is not None]
        if not G: update_day(day); continue
        games, ovr = [], {}
        for g in G:
            b = DOC[g["id"]]; L = g["lines"]; cl = L["close"]
            for t in (g["home"], g["away"]):
                played = {p["n"] for p in (b.get("ps") or {}).get(t, []) if p.get("played") and (p.get("min") or 0) > 0}
                for p in PL.get(t, {}).get("players", []): ovr[f"{t}:{p['name']}"] = "active" if p["name"] in played else "out"
            games.append(dict(away=g["away"], home=g["home"], id=g["id"], eid=g["id"].lstrip("e"), kst=kst(g["start"]).strftime("%H:%M"), time="",
                              factors=dict(home=factors(g["home"], g), away=factors(g["away"], g)), sit=0, note="", unc=None, unc2=[],
                              mkt=[cl["spread"], cl["total"]], open=[(L.get("open") or cl).get("spread"), (L.get("open") or cl).get("total")],
                              ml=L.get("ml") or {}, grade="B", ctx=[], players=[], picks=[], against=[]))
        kd = (day + dt.timedelta(days=1)).isoformat()
        save(os.path.join(WD, "slate.json"), dict(date=kd, date_label=kd, us_date=str(day), lede="", warn="", limits="", sources=[], games=games))
        save(os.path.join(WD, "teams.json"), T); save(ovr_path, ovr)
        subprocess.run([sys.executable, "lineup.py", "--apply", os.path.join(WD, "slate.json")], cwd=BACK, check=True, capture_output=True, text=True)
        subprocess.run([sys.executable, os.path.join(MODEL, "sim.py"), WD], cwd=MODEL, check=True, capture_output=True, text=True, env=dict(os.environ, SIM_N=NSIM))
        Z = np.load(os.path.join(WD, "samples.npz"))
        for g in G:
            k = g["away"] + g["home"]; b = DOC[g["id"]]; cl = g["lines"]["close"]
            fm, ft = Z[k + "|full_m"], Z[k + "|full_t"]; hv, tv = cl["spread"], cl["total"]
            v = fm + hv; pa = float((v > 0).sum() / max(1, (v != 0).sum())); o = float((ft > tv).sum() / max(1, (ft != tv).sum()))
            ks = sorted(b["periods"], key=int)
            log.append(dict(date=kd, id=g["id"], home=g["home"], away=g["away"], m=round(float(fm.mean()), 2), t=round(float(ft.mean()), 2),
                            hw=round(float((fm > 0).mean()), 3), p_ah=round(pa, 3), p_ou=round(o, 3), hv=hv, tv=tv,
                            qt=[round(float(Z[f"{k}|q{i}_t"].mean()), 2) for i in (1, 2, 3, 4)], qm=[round(float(Z[f"{k}|q{i}_m"].mean()), 2) for i in (1, 2, 3, 4)],
                            fh=g["hs"], fa=g["as"], qa=[[b["periods"][q].get(g["home"], 0), b["periods"][q].get(g["away"], 0)] for q in ks], bt=True))
        if not QUIET: print(day, len(G), "games", flush=True)
        update_day(day)
finally:
    if ovr_bak is None:
        if os.path.exists(ovr_path): os.remove(ovr_path)
    else: open(ovr_path, "wb").write(ovr_bak)
save(OUT, log)
# ---- 채점 ----
def score(rows):
    ah = [0, 0]; ou = [0, 0]; em, et = [], []
    for r in rows:
        am, at = r["fh"] - r["fa"], r["fh"] + r["fa"]; em.append(r["m"] - am); et.append(r["t"] - at)
        g1, r1 = r["m"] + r["hv"], am + r["hv"]
        if g1 and r1: ah[1] += 1; ah[0] += (g1 > 0) == (r1 > 0)
        g2, r2 = r["t"] - r["tv"], at - r["tv"]
        if g2 and r2: ou[1] += 1; ou[0] += (g2 > 0) == (r2 > 0)
    return dict(n=len(rows), ah=ah, ou=ou, mae_m=round(float(np.mean(np.abs(em))), 3), mae_t=round(float(np.mean(np.abs(et))), 3),
                bias_m=round(float(-np.mean(em)), 2), bias_t=round(float(-np.mean(et)), 2),
                brier_ah=round(float(np.mean([(r["p_ah"] - (1 if r["fh"] - r["fa"] + r["hv"] > 0 else 0)) ** 2 for r in rows if r["fh"] - r["fa"] + r["hv"] != 0])), 4),
                brier_ou=round(float(np.mean([(r["p_ou"] - (1 if r["fh"] + r["fa"] > r["tv"] else 0)) ** 2 for r in rows if r["fh"] + r["fa"] != r["tv"]])), 4))
res = score(log); print(json.dumps(dict(sets=SETS, **res), ensure_ascii=False))
