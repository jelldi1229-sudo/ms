"""조합 및 기록 화면 자료: 총평 픽(talk_manual 의 eye)·급과 조합(combo)·채점 결과(eye_log)를 날짜별로 묶어 site/data/record.json 으로 만든다.
grade.py 가 채점 뒤 부른다. 경기 전 픽도 넣는다. w 는 적중 true / 미적중 false / 무효 null, 아직 안 끝난 경기는 fh 가 없다."""
import os
from common import DATA, MODEL, KO, load, save, now_kst

def build():
    L = load(os.path.join(MODEL, "eye_log.json"), {}) or {}; TM = load(os.path.join(MODEL, "talk_manual.json"), {}) or {}; out = []
    for d in sorted({e["date"] for e in L.values()} | {d for d, m in TM.items() if m.get("eye")}, reverse=True):
        m = TM.get(d) or {}; ey = m.get("eye") or {}; G = []
        nba = {g["id"]: g for g in (load(os.path.join(DATA, d + ".json"), {}) or {}).get("nba") or []}
        for i in sorted(set(ey) | {e["id"] for e in L.values() if e["date"] == d}, key=lambda i: ((nba.get(i) or {}).get("start") or "", list(nba).index(i) if i in nba else 99)):
            e, r, g = ey.get(i) or {}, L.get(f"{d}|{i}"), nba.get(i) or {}
            if r: a, h = r["g"].split("@")
            elif g and g.get("status") != "final": a, h = g["a"]["k"], g["h"]["k"]
            else: continue                       # 확정 안 된 채 끝난 경기는 기록하지 않는다
            src = r or e; x = dict(id=i, h=h, a=a, hn=KO.get(h, h), an=KO.get(a, a), t=g.get("start"))
            if r: x["fa"], x["fh"] = map(int, r["f"].split("-"))
            elif e.get("fixed") is not True: x["dr"] = 1    # 초안
            for k in ("ml", "ah", "ou"):
                p = src.get(k)
                if p: x[k] = dict(s=p["side"], v=p["odd"] if k == "ml" else p["tv"] if k == "ou" else p["hv"] if p["side"] == "h" else -p["hv"], w=p.get("w") if r else None)
                if p and k == "ml":                      # u = 역배 (핸디 점수를 받는 팀의 승. 핸디가 없으면 배당 2.00 이상)
                    hv = (src.get("ah") or {}).get("hv")
                    if ((hv if p["side"] == "h" else -hv) > 0) if hv else (p.get("odd") or 0) >= 2: x[k]["u"] = 1
                if p and k != "ml" and (e.get(k) or {}).get("odd"):      # 핸디·언오버 배당 (픽을 낼 때 값, mv = 라인이 움직인 뒤 받은 값)
                    x[k]["o"] = e[k]["odd"]
                    if e[k].get("mv"): x[k]["mv"] = 1
            G.append(x)
        if not G: continue
        o = dict(d=d, g=G); C = m.get("combo")
        if C and C.get("tiers"):
            o["c"] = dict(tiers={k: {f: v.get(f) for f in ("t", "for", "lose", "over", "ask", "wait", "waited") if v.get(f)} for k, v in C["tiers"].items()}, boxes=C.get("boxes") or [], small=C.get("small"), odds=C.get("odds") or {}, fixed=C.get("fixed") is True, at=C.get("fixed_at"))
        out.append(o)
    save(os.path.join(DATA, "record.json"), dict(updated=now_kst().strftime("%Y-%m-%d %H:%M"), days=out)); return out

if __name__ == "__main__":
    for x in build(): print(x["d"], len(x["g"]), "조합" if x.get("c") else "")
