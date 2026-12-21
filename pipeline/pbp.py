"""ESPN 경기 기록(플레이 하나하나)으로 팀 성향 재료를 경기별로 쌓는다 → model/backfill/pbp_agg.json
경기·팀마다: 쿼터별 득실·턴오버, 슛 거리별 시도·성공(골밑·짧은 거리·중거리·3점), 어시스트 받은 3점·골밑 득점(킥아웃·패스 플레이),
돌파 마무리, 커팅, 풋백(공격 리바운드 뒤 바로), 풀업 3점, 속공(수비 리바운드·스틸 뒤 8초 안 슛), 뺏긴 턴오버(스틸)·죽은 턴오버,
4쿼터 막판 5분 접전 득실. 새로 끝난 경기만 받는다(이미 받은 경기는 건너뜀)."""
import json, os, re, glob, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import BACK, load, save

OUT = os.path.join(BACK, "pbp_agg.json")
AGG = load(OUT, {}) or {}
URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={}"
FT = re.compile(r"(\d+)-foot")

def secs(c, per):
    s = (c or {}).get("displayValue") or "0"
    try: rem = int(s.split(":")[0]) * 60 + float(s.split(":")[1]) if ":" in s else float(s)
    except Exception: rem = 0.0
    ln = 720 if per <= 4 else 300
    return ln - rem, rem

def zone(tx, typ):
    if "three point" in tx: return "3"
    m = FT.search(tx)
    if m:
        f = int(m.group(1))
        return "rim" if f <= 4 else ("short" if f <= 9 else "mid")
    t = typ.lower()
    return "rim" if any(k in t for k in ("layup", "dunk", "tip", "alley")) else "mid"

def agg(job):
    eid, H, A = job
    try:
        with urllib.request.urlopen(urllib.request.Request(URL.format(eid), headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r: d = json.loads(r.read())
    except Exception as e:
        return eid, None
    comp = ((d.get("header") or {}).get("competitions") or [{}])[0]
    ids = {str(c["team"]["id"]): c["team"]["abbreviation"] for c in comp.get("competitors", [])}
    if len(ids) != 2 or (comp.get("status") or {}).get("type", {}).get("completed") is not True: return eid, None
    hid = next(str(c["team"]["id"]) for c in comp["competitors"] if c.get("homeAway") == "home")
    T = {a: dict(q_tov=[0] * 5, q_pts=[0] * 5, fga={"rim": 0, "short": 0, "mid": 0, "3": 0}, fgm={"rim": 0, "short": 0, "mid": 0, "3": 0},
                 ast3=0, astrim=0, ast2=0, drv_a=0, drv_m=0, cut_m=0, pb_a=0, pb_m=0, pu3_a=0, pu3_m=0, tr_a=0, tr_pts=0, tov=0, tov_live=0, stl=0,
                 fta=0, ftm=0, late_tov=0, cl_pts=0, cl_opp=0, cl=0) for a in ids.values()}
    other = {a: b for a in ids.values() for b in ids.values() if a != b}
    last_gain = {}   # 팀별 마지막으로 공을 얻은 시점(수비 리바운드·상대 턴오버) — (기간, 경과초)
    last_orb = {}
    cl_on = False; hs = as_ = 0
    for p in d.get("plays") or []:
        per = (p.get("period") or {}).get("number") or 1; el, rem = secs(p.get("clock"), per)
        typ = (p.get("type") or {}).get("text") or ""; tx = (p.get("text") or "").lower()
        tid = str((p.get("team") or {}).get("id") or ""); tm = ids.get(tid); qi = min(per, 5) - 1
        hs, as_ = p.get("homeScore", hs), p.get("awayScore", as_)
        if per == 4 and rem <= 300 and not cl_on:
            cl_on = True; cl_close = abs((hs or 0) - (as_ or 0)) <= 6
            for a in T.values(): a["cl"] = 1 if cl_close else 0
        if not tm: continue
        X = T[tm]
        if "turnover" in typ.lower() or "turnover" in tx:
            X["tov"] += 1; X["q_tov"][qi] += 1
            if per >= 4 and rem <= 300: X["late_tov"] += 1
            if "steal" in tx: X["tov_live"] += 1; T[other[tm]]["stl"] += 1
            last_gain[other[tm]] = (per, el); continue
        if "defensive rebound" in typ.lower(): last_gain[tm] = (per, el); continue
        if "offensive rebound" in typ.lower(): last_orb[tm] = (per, el); continue
        if "free throw" in typ.lower():
            X["fta"] += 1
            if p.get("scoringPlay"): X["ftm"] += 1; X["q_pts"][qi] += 1
            if p.get("scoringPlay") and cl_on and per >= 4: X["cl_pts"] += 1; T[other[tm]]["cl_opp"] += 1
            continue
        if "makes" in tx or "misses" in tx:
            if "free throw" in tx: continue
            z = zone(tx, typ); mk = "makes" in tx; v = p.get("scoreValue") or 0
            X["fga"][z] += 1
            if mk:
                X["fgm"][z] += 1; X["q_pts"][qi] += v
                if "assists" in tx:
                    if z == "3": X["ast3"] += 1
                    else: X["ast2"] += 1
                    if z == "rim": X["astrim"] += 1
                if cl_on and per >= 4: X["cl_pts"] += v; T[other[tm]]["cl_opp"] += v
            tl = typ.lower()
            if "driving" in tl: X["drv_a"] += 1; X["drv_m"] += mk
            if "cutting" in tl and mk: X["cut_m"] += 1
            if "putback" in tl or "tip" in tl:
                X["pb_a"] += 1; X["pb_m"] += mk
            if z == "3" and ("pullup" in tl or "step back" in tl): X["pu3_a"] += 1; X["pu3_m"] += mk
            g = last_gain.get(tm)
            if g and g[0] == per and 0 <= el - g[1] <= 8: X["tr_a"] += 1; X["tr_pts"] += v if mk else 0
            last_gain.pop(tm, None)
    out = {}
    for a, X in T.items():
        me = H if a == ids[hid] else A; X["home"] = a == ids[hid]; X["opp"] = A if me == H else H; out[me] = X
    return eid, dict(date=(comp.get("date") or "")[:10], teams=out)

if __name__ == "__main__":
    eids = []
    for f in glob.glob(os.path.join(BACK, "docs/*.json")):
        x = json.load(open(f))
        if x.get("status") == "closed" and x.get("eid") and str(x["eid"]) not in AGG: eids.append((str(x["eid"]), x["home"], x["away"]))
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    eids = eids[:lim]; n = 0
    with ThreadPoolExecutor(6) as ex:
        for eid, a in ex.map(agg, eids):
            if a: AGG[eid] = a; n += 1
    save(OUT, AGG, compact=True)
    print(f"pbp: +{n}경기 (누적 {len(AGG)})")
