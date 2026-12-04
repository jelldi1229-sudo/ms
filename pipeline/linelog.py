"""끝난 경기의 마감 라인(핸디·총점)과 결과를 한 파일로 모은다 → site/data/lines.json
행: [날짜, 홈, 원정, 홈점수, 원정점수, 핸디(홈 기준 마감), 총점 마감, 핸디 개장, 총점 개장]
출처: ESPN pickcenter(DraftKings). 홈 핸디가 음수면 홈이 우세."""
import os, glob, json
from common import BACK, DATA, save

def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(BACK, "docs", "*.json"))):
        try: x = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        L = x.get("lines") or {}; c = L.get("close") or {}; o = L.get("open") or {}
        sc = x.get("score") or {}; h, a = x.get("home"), x.get("away")
        if h not in sc or a not in sc or c.get("spread") is None or c.get("total") is None: continue
        rows.append([x["date"], h, a, sc[h], sc[a], c["spread"], c["total"], o.get("spread"), o.get("total")])
    rows.sort(key=lambda r: (r[0], r[1]))
    save(os.path.join(DATA, "lines.json"), {"src": "ESPN(DraftKings) 마감 라인", "rows": rows})
    print("lines.json", len(rows), "경기")

if __name__ == "__main__": main()
