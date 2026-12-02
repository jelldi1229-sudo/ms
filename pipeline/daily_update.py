"""Daily rating update — replays the NBA 베팅 보드 model's two daily updaters for every finished day not yet rated.
  1) per-game efficiency residual nudge (params.nudge_alpha, cap 0.4/game) + pace nudge 10% of error/2   (update.py)
  2) market pull of the off−de gap toward DK closing-spread ratings, mkt_w per day (off+de unchanged)   (ratings.py)
State: model/state.json {"rated_through": "YYYY-MM-DD" (US date)}."""
import json, glob, os, datetime as dt
import numpy as np
from common import MODEL, BACK, STATE, load, save

T = json.load(open(os.path.join(MODEL, "teams.json"))); P = json.load(open(os.path.join(MODEL, "params.json")))
S = json.load(open(os.path.join(BACK, "dbdocs/meta_schedule.json")))["games"]
DOC = {}
for f in glob.glob(os.path.join(BACK, "docs/*.json")):
    d = json.load(open(f)); DOC[d["id"]] = d
usd = lambda s: (dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date()
CAL, LG, HE, LP = P["cal"], P["lg_ortg"], P["home_edge"], P.get("lg_pace", 100.5)
NA = P.get("nudge_alpha", 0.03); PB = P.get("pace_bias", 0.0)
cap = lambda x, c: max(-c, min(c, x))
st = load(STATE, {}) or {}
done = dt.date.fromisoformat(st.get("rated_through", "2026-12-01"))
today_us = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date()
closed = sorted([g for g in S if g.get("status") == "closed"], key=lambda g: g["start"])
days = sorted({usd(g["start"]) for g in closed if done < usd(g["start"]) < today_us})

def market_pull(upto):
    G = [g for g in closed if usd(g["start"]) <= upto and (g.get("lines") or {}).get("close", {}).get("spread") is not None]
    teams = sorted({g["home"] for g in G} | {g["away"] for g in G}); ix = {t: i for i, t in enumerate(teams)}
    if not G: return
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

ng = 0
for day in days:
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
        n = len(b.get("periods", {}))
        pace_obs = poss * 48 / (48 + 5 * max(0, n - 4))
        pe = pace_obs - (H["pace"] + A["pace"] - LP + PB)
        for t in (h, a): T[t]["pace"] = round(T[t]["pace"] + 0.10 * pe / 2, 2)
        ng += 1
    market_pull(day)
STD = load(os.path.join(BACK, "dbdocs/meta_standings.json"), {}).get("teams", {})
for t, r in STD.items():
    if t in T: T[t]["rec"] = f"{r['w']}-{r['l']}"
json.dump(T, open(os.path.join(MODEL, "teams.json"), "w"), ensure_ascii=False, indent=1)
if days: st["rated_through"] = days[-1].isoformat()
save(STATE, st)
print(f"daily_update: {ng} games over {len(days)} days, rated through {st.get('rated_through')}")
