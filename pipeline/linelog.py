"""끝난 경기의 마감 라인(핸디·총점)과 결과를 한 파일로 모은다 → site/data/lines.json
행: [날짜, 홈, 원정, 홈점수, 원정점수, 핸디(홈 기준 마감), 총점 마감, 핸디 개장, 총점 개장,
     홈 승 배당, 원정 승 배당, 홈 핸디 배당, 원정 핸디 배당, 오버 배당, 언더 배당]  (배당은 소수 배당, 없으면 null)
출처: ESPN pickcenter(DraftKings). 홈 핸디가 음수면 홈이 우세."""
import os, glob, json
from common import BACK, DATA, save

def dec(a):   # 미국식 배당 -> 소수 배당
    if a is None: return None
    a = float(a)
    return round(1 + (100 / -a if a < 0 else a / 100), 3)

def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(BACK, "docs", "*.json"))):
        try: x = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        L = x.get("lines") or {}; c = L.get("close") or {}; o = L.get("open") or {}
        sc = x.get("score") or {}; h, a = x.get("home"), x.get("away")
        if h not in sc or a not in sc or c.get("spread") is None or c.get("total") is None: continue
        ml = L.get("ml") or {}; pc = None
        try:
            cp = os.path.join(BACK, "espn_cache", "sum_%s.json" % x.get("eid"))
            if os.path.exists(cp): pc = ((json.load(open(cp, encoding="utf-8")).get("pickcenter") or [None])[0])
        except Exception: pc = None
        pc = pc or {}; ho = pc.get("homeTeamOdds") or {}; ao = pc.get("awayTeamOdds") or {}
        mh = ml.get("home") if ml.get("home") is not None else ho.get("moneyLine"); ma = ml.get("away") if ml.get("away") is not None else ao.get("moneyLine")
        rows.append([x["date"], h, a, sc[h], sc[a], c["spread"], c["total"], o.get("spread"), o.get("total"),
                     dec(mh), dec(ma), dec(ho.get("spreadOdds")), dec(ao.get("spreadOdds")), dec(pc.get("overOdds")), dec(pc.get("underOdds"))])
    rows.sort(key=lambda r: (r[0], r[1]))
    save(os.path.join(DATA, "lines.json"), {"src": "ESPN(DraftKings) 마감 라인·배당", "rows": rows}, compact=True)
    print("lines.json", len(rows), "경기")

if __name__ == "__main__": main()
