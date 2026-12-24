"""총평 픽 기록(사이트 '기록' 화면): model/eye_log.json(확정한 총평 픽 채점 결과)을 날짜별로 묶어 site/data/record.json 으로 만든다.
grade.py 가 채점 뒤 부른다. w 는 적중 true / 미적중 false / 무효 null."""
import os
from common import DATA, MODEL, KO, load, save, now_kst

def build():
    L = load(os.path.join(MODEL, "eye_log.json"), {}) or {}; days = {}
    for e in L.values(): days.setdefault(e["date"], []).append(e)
    out = []
    for d in sorted(days, reverse=True):
        nba = sorted((load(os.path.join(DATA, d + ".json"), {}) or {}).get("nba") or [], key=lambda g: g.get("start") or "")   # 경기 목록과 같은 순서
        pos = {g["id"]: i for i, g in enumerate(nba)}; G = []
        for e in sorted(days[d], key=lambda e: (pos.get(e["id"], 99), e["id"])):
            a, h = e["g"].split("@"); fa, fh = map(int, e["f"].split("-")); x = dict(id=e["id"], h=h, a=a, hn=KO.get(h, h), an=KO.get(a, a), fh=fh, fa=fa)
            if e.get("ml"): x["ml"] = dict(s=e["ml"]["side"], v=e["ml"]["odd"], w=e["ml"]["w"])
            if e.get("ah"): x["ah"] = dict(s=e["ah"]["side"], v=e["ah"]["hv"] if e["ah"]["side"] == "h" else -e["ah"]["hv"], w=e["ah"]["w"])
            if e.get("ou"): x["ou"] = dict(s=e["ou"]["side"], v=e["ou"]["tv"], w=e["ou"]["w"])
            G.append(x)
        out.append(dict(d=d, g=G))
    save(os.path.join(DATA, "record.json"), dict(updated=now_kst().strftime("%Y-%m-%d %H:%M"), days=out)); return out

if __name__ == "__main__":
    for x in build(): print(x["d"], len(x["g"]))
