"""별도 검토(지침 원문 30): python3 pipeline/review.py D id → 글과 픽 출력 / --save 파일 → model/review/D.json 에 저장. 숫자만 바뀐 글은 다시 검토하지 않아도 된다."""
import hashlib, json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def sig(P, e): return hashlib.md5((re.sub(r"[\d.,]+", "#", "\n".join(P)) + "|".join(str((e.get(k) or {}).get("side")) for k in ("ml", "ah", "ou"))).encode()).hexdigest()[:12]
def load(D):
    f = f"{ROOT}/model/review/{D}.json"; return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
def problem(R, i, P, e):
    r = R.get(i)
    if not r: return "별도 검토를 안 받음"
    if r.get("sig") != sig(P, e): return "검토 뒤에 글이나 픽이 바뀜"
    no = [c for c in r["checks"] if not c.get("ok")]
    if no or r.get("verdict") != "통과": return "검토에서 어김: " + " / ".join(f"{c['n']}번 {c.get('note', '')[:80]}" for c in no)
def main():
    D, i = sys.argv[1:3]; M = json.load(open(f"{ROOT}/model/talk_manual.json", encoding="utf-8"))[D]; P, e = M["games"][i], M["eye"][i]
    if "--save" in sys.argv:
        r = json.load(open(sys.argv[sys.argv.index("--save") + 1], encoding="utf-8")); assert sorted(c["n"] for c in r["checks"]) == list(range(1, 15)), "열네 가지가 다 있어야 한다"; assert all(len(c.get("q") or c.get("note") or "") >= 8 for c in r["checks"]), "근거 문장이나 이유가 비었다"
        if any(not c["ok"] for c in r["checks"]): r["verdict"] = "어김"
        os.makedirs(f"{ROOT}/model/review", exist_ok=True); R = load(D); r.update(sig=sig(P, e), at=time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() + 32400))); R[i] = r; json.dump(R, open(f"{ROOT}/model/review/{D}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(i, r["verdict"]); return
    print("\n".join(P)); print("\n--- 픽", {k: {a: b for a, b in e[k].items() if a in ("side", "hv", "tv", "odd")} for k in ("ml", "ah", "ou")}); print("--- 흐름 근거", json.dumps(e.get("form"), ensure_ascii=False)); print("--- 결장", json.dumps(e.get("who"), ensure_ascii=False))
if __name__ == "__main__": main()
