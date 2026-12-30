"""[32 홈·원정 색깔과 이기는 그림] 홈팀은 홈에서, 원정팀은 원정에서 어떤 팀인지 뽑는다(지침 원문 31).
일반승 → 핸디 → 언오버를 차례로 볼 때 쓰는 재료다. 이 숫자로 픽을 정하지 않는다. flow.py 가 부른다."""
LOW = {"실점", "실책", "상대 3점"}   # 적을수록 1위
opp = lambda d, t: next(x for x in d["teams"] if x != t)
mg = lambda d, t: d["score"][t] - d["score"][opp(d, t)]
def split(X, t, home):
    """X 중 t 의 홈(또는 원정) 경기 평균. 경기가 없으면 None."""
    L = [d for d in X if (d["home"] == t) == home]; n = len(L)
    if not n: return None
    s = lambda k, o=False: sum(d["ts"][opp(d, t) if o else t].get(k) or 0 for d in L)
    pc = lambda a, b: 100 * a / b if b else 0
    return {"득실": sum(mg(d, t) for d in L) / n, "득점": sum(d["score"][t] for d in L) / n, "실점": sum(d["score"][opp(d, t)] for d in L) / n,
            "속도": s("poss") / n, "실책": s("tov") / n, "끌어낸 실책": s("tov", True) / n, "3점": pc(s("tpm"), s("tpa")), "3점 시도": s("tpa") / n,
            "상대 3점": pc(s("tpm", True), s("tpa", True)), "벤치": s("bench") / n}
def show(g, A, FW=None):
    print("=== [32 홈·원정 색깔] 홈팀은 홈에서, 원정팀은 원정에서 본다. 이 숫자는 이기는 그림을 그리는 재료이지 픽의 답이 아니다. 순서는 일반승 → 핸디 → 언오버. eye.scene 에 적는다(원문 31)")
    for s, home, nm in (("h", True, "홈"), ("a", False, "원정")):
        t = g[s]["k"]; X = A.get(t) or []; z = split(X, t, home)
        if not z: print(f"-- {g[s]['n']} {nm} 경기 없음"); continue
        al = {q: v for q in A if (v := split(A[q], q, home))}
        rk = lambda k: 1 + sum((v[k] < z[k]) if k in LOW else (v[k] > z[k]) for v in al.values())
        L = [d for d in X if (d["home"] == t) == home]; o = split(X, t, not home)
        print(f"-- {g[s]['n']} {nm} {len(L)}경기: " + " · ".join(f"{k} {v:.1f}({rk(k)}위)" for k, v in z.items()))
        if o: print(f"     반대로 {'원정' if home else '홈'}에서는 득실 {o['득실']:+.1f}, {o['득점']:.0f}-{o['실점']:.0f}")
        b = max(L, key=lambda d: abs(mg(d, t)))
        if len(L) > 1: print(f"     부풀린 경기 확인: 가장 크게 갈린 {b['date'][5:]} {opp(b, t)} {mg(b, t):+.0f}점을 빼면 득실 {(z['득실'] * len(L) - mg(b, t)) / (len(L) - 1):+.1f}")
        ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}   # 영어 이름 → 사이트 이름
        off = {y["n"] for y in g[s].get("inj") or [] if y.get("st") == "결장"}
        seen = {}
        for d in L:
            for p in d["ps"][t]:
                if p.get("played") and p["min"] > 0 and ko.get(p["n"], p["n"]) in off: seen.setdefault(p["n"], []).append(d)
        for n, w in seen.items():
            r = [d for d in L if d not in w]
            print(f"     오늘 빠지는 {ko.get(n, n)} 선수가 뛴 {nm} 경기가 {len(w)}번 섞임" + (f" | 없던 {len(r)}경기 평균 {sum(d['score'][t] for d in r)/len(r):.0f}-{sum(d['score'][opp(d, t)] for d in r)/len(r):.0f}" if r else ""))
