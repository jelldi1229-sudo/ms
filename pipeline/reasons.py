"""근거별 채점: 총평에서 쓴 근거가 실제로 맞았는지 쌓는다 → model/reason_log.json. python3 pipeline/reasons.py (run.py 가 채점 뒤 부른다)
참고용이다. 이 숫자로 픽을 정하거나 뒤집지 않는다. 같은 기간 리그 오버 비율을 늘 같이 본다."""
import glob, json, os
from collections import defaultdict
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda p: json.load(open(os.path.join(ROOT, p), encoding="utf-8"))


def tally():
    L, TM = J("model/eye_log.json"), J("model/talk_manual.json")
    docs = {}
    for f in glob.glob(os.path.join(ROOT, "model/backfill/docs/e*.json")):
        d = json.load(open(f, encoding="utf-8"))
        if d.get("status") == "closed" and d.get("ts"): docs[d["date"], d["away"], d["home"]] = d
    O = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    def add(s, k, w): O[s][k][0] += bool(w); O[s][k][1] += 1
    for v in L.values():
        D, i = v["date"], v["id"]; e = (TM.get(D, {}).get("eye") or {}).get(i) or {}
        ah, ou = v.get("ah") or {}, v.get("ou") or {}; cv, co = ah.get("cov"), ou.get("cov")
        for k, nm in (("ml", "일반승"), ("ah", "핸디"), ("ou", "언오버")):
            p = v.get(k) or {}
            if p.get("w") is None: continue
            add("픽", nm + ({"o": " 오버", "u": " 언더"}[p["side"]] if k == "ou" else ""), p["w"])
            for r in (e.get("reasons") or {}).get(k) or []: add(f"{nm} 근거(그 픽이 맞았나)", r.get("k"), p["w"])
            if k != "ml" and v.get("m_" + k): add("사이트 픽과 비교", nm + (" 같음" if v["m_" + k]["side"] == p["side"] else " 다름"), p["w"])
        if co in ("o", "u"): add("그 기간 결과", "리그 오버", co == "o")
        for n, f in v.get("items") or []:
            if f in ("h", "a") and cv in ("h", "a"): add("핸디 항목이 가리킨 쪽", n, f == cv)
        for n, f in v.get("ou_items") or []:
            if f in ("o", "u") and co in ("o", "u"): add("언오버 항목이 가리킨 쪽", n + (" 오버" if f == "o" else " 언더"), f == co)
        a, h = v["g"].split("@"); d = docs.get((D, a, h))
        if d:
            T = d["ts"]; X = {"리바운드": ("reb", lambda t: t["oreb"] + t["dreb"]), "골밑": ("in", lambda t: t["paint"]), "외곽": ("out", lambda t: t["tpm"])}
            for n, (k, f) in X.items():
                s = ((e.get("fights") or {}).get(k) or {}).get("edge"); df = f(T[h]) - f(T[a])
                if s in ("h", "a") and df:
                    ok = (df > 0) == (s == "h"); add("싸움을 맞혔나", n, ok)
                    if ok and cv in ("h", "a"): add("맞힌 싸움이 핸디까지 갔나", n, cv == s)
    return O, L


if __name__ == "__main__":
    O, L = tally()
    out = {"until": max(v["date"] for v in L.values()), "note": "[맞음, 전체]. 참고용, 픽을 정하는 근거가 아니다", "sum": {s: {k: v for k, v in sorted(z.items(), key=lambda x: -x[1][1])} for s, z in O.items()}}
    json.dump(out, open(os.path.join(ROOT, "model/reason_log.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("근거별 채점", out["until"], "까지")
    for s, z in out["sum"].items(): print(f" [{s}] " + ", ".join(f"{k} {a}/{b}" for k, (a, b) in z.items()))
