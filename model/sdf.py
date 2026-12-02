"""11/3 경기별 분산 배수 — ens/fit_sd.py 적합(3시즌 2,139경기). 마진만(토탈은 경기 전 3PA 로 분산 차이 없음).
factor(home, away, spread, date) → 마진 SD 배수 (0.9~1.12). 예상 3PA = (홈 3PA + 원정 허용 3PA)/2 + (원정 3PA + 홈 허용 3PA)/2, 시즌 리그 평균 대비."""
import json, os, glob
HERE = os.path.dirname(os.path.abspath(__file__)); SC = json.load(open(os.path.join(HERE, "ens/sd_coef.json")))
_T = {}
def team3(date):
    if date in _T: return _T[date]
    T = {}
    for f in glob.glob(os.path.join(HERE, "backfill/docs/*.json")):
        d = json.load(open(f)); d = d.get("data", d)
        if not d.get("score") or not d.get("ts") or len(d["ts"]) != 2 or d.get("date", "9") >= date: continue
        a, b = list(d["ts"])
        for t, o in ((a, b), (b, a)):
            v = T.setdefault(t, [0, 0, 0]); v[0] += d["ts"][t]["tpa"]; v[1] += d["ts"][o]["tpa"]; v[2] += 1
    _T[date] = T; return T
def e3(home, away, date):
    T = team3(date); h, a = T.get(home), T.get(away)
    if not h or not a or h[2] < 5 or a[2] < 5: return None
    lg = 2 * sum(v[0] for v in T.values()) / sum(v[2] for v in T.values())
    return (h[0] / h[2] + a[1] / a[2]) / 2 + (a[0] / a[2] + h[1] / h[2]) / 2 - lg
def factor(home, away, spread, date):
    f = 1.0; x = e3(home, away, date)
    if x is not None:
        E = SC["e3_edges"]; i = 0 if x < E[1][0] else 1 if x < E[2][0] else 2 if x < E[3][0] else 3; f *= SC["fm3"][i]
    s = abs(spread)
    for (lo, hi), m in zip(SC["sp_edges"], SC["fms"]):
        if lo <= s < hi: f *= m
    return max(0.9, min(1.12, round(f, 3)))
