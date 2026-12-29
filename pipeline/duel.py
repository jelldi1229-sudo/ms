"""[28 구간별 선수] 2·3·4·5·10경기와 시즌을 나란히. [29 빅맨 짝끼리] 4·5번 짝(투빅 등)을 팀끼리 맞대고, 그 짝으로 나온 경기의 공수를 구간별로 본다(지침 원문 29). flow.py 가 부른다."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); K = (2, 3, 4, 5, 10)
def names(g, s, X):
    ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}; en = {v: n for n, v in ko.items()}
    for k, v in json.load(open(f"{ROOT}/model/names_ko.json", encoding="utf-8")).items():
        if isinstance(v, str) and any(p["n"] == k for d in X[-15:] for p in d["ps"][g[s]["k"]]): en.setdefault(v, k)
    return en
def games(X, t, n): return [(d, p) for d in X for p in d["ps"][t] if p["n"] == n and p.get("played") and p["min"] > 0]
def cut(L): return [(str(k), L[-k:]) for k in K if len(L) >= k] + [("시즌", L)]
def five(d, t): return [p for p in d["ps"][t] if p.get("starter")]
def team(Q, t, F):
    if not Q: return "없음"
    A, B = {}, {}; n = len(Q)
    for d in Q:
        for k, v in d["ts"][t].items(): A[k] = A.get(k, 0) + (v or 0)
        for k, v in d["ts"][F.opp(d, t)].items(): B[k] = B.get(k, 0) + (v or 0)
    ps = (A["poss"] + B["poss"]) / 2
    return (f"{F.wl(Q, t)} | 100번 공격 {100*A['pts']/ps:.0f} 수비 {100*B['pts']/ps:.0f} | 유효야투 {100*(A['fgm']+.5*A['tpm'])/A['fga']:.0f}% 상대 {100*(B['fgm']+.5*B['tpm'])/B['fga']:.0f}% | 골밑 {A['paint']/n:.0f}-{B['paint']/n:.0f} | "
            f"공격리바율 {100*A['oreb']/(A['oreb']+B['dreb']):.0f}% 수비리바율 {100*A['dreb']/(A['dreb']+B['oreb']):.0f}% | 3점 {A['tpm']/n:.0f}/{A['tpa']/n:.0f} 상대 {B['tpm']/n:.0f}/{B['tpa']/n:.0f} | 합계 {(A['pts']+B['pts'])/n:.0f}")
def show(g, A, F, lu=None):
    N = {}
    for s in "ha":
        en = names(g, s, A[g[s]["k"]]); N[s] = [en.get(x.split("(")[0]) for x in (lu or {}).get(s) or []]
    if any(len(v) != 5 or None in v for v in N.values()): print("\n[28][29] 선발 다섯을 eye.lineup 에 로스터 이름으로 적은 뒤 다시 돌린다", N); return
    print("\n=== [28 구간별 선수] 시즌이나 5·10경기 하나만 보지 않는다. 2·3·4·5·10경기와 시즌을 나란히 놓고 ① 올라오는지 식는지 ② 역할이 바뀐 것인지(시간·슛 시도) 성공률만 뛴 것인지 ③ 누가 빠졌을 때 나온 숫자인지 가린다. 2~3경기는 신호로 보고, 3점 성공률이 터진 것만으로 픽을 정하지 않는다(원문 24·29)")
    for z in range(5):
        print(f"  {z+1}번")
        for s in "ha":
            t = g[s]["k"]; L = games(A[t], t, N[s][z]); r = []
            for nm, q in cut(L):
                f = lambda k: sum(p.get(k) or 0 for _, p in q); m = len(q)
                r.append(f"{nm}: {f('min')/m:.0f}분 {f('pts')/m:.0f}점 {f('reb')/m:.0f}리 야투{100*f('fgm')/max(1, f('fga')):.0f}%({f('fga')/m:.0f}개) 3점{f('tpm')}/{f('tpa')}")
            print(f"    {g[s]['n']} {lu[s][z]} | " + " · ".join(r) + (f" | 마지막 출전 {L[-1][0]['date'][5:]}" if L else ""))
    H = json.load(open(f"{ROOT}/model/names_ko.json", encoding="utf-8")); pos = {}
    for X in A.values():
        for d in X:
            for t in d["teams"]:
                for p in d["ps"][t]: pos[p["n"]] = p.get("pos") or pos.get(p["n"], "")
    big = lambda d, t: sum((pos.get(p["n"]) or "")[-1:] == "C" for p in five(d, t))
    print("\n=== [29 빅맨 짝끼리] 두 팀의 4·5번 짝을 서로 맞댄다. 둘 다 투빅이면 '투빅이라서'는 이유가 못 된다. 어느 짝이 공수에서 나은지 본다. 짝으로 선발 나온 경기를 구간별로 놓고, 그날 상대가 누구였는지 가린 뒤 쓴다(원문 14·29). 함께 뛴 시간만의 공수는 데이터발러 get_wowy 로 확인하고, 함께 있을 때와 한 명만 있을 때를 나란히 본다")
    for s in "ha":
        t = g[s]["k"]; X = A[t]; a, b = N[s][3], N[s][4]; st = lambda d, n: any(p["n"] == n for p in five(d, t))
        W = [d for d in X if st(d, a) and st(d, b)]; o = [d for d in X if st(d, a) != st(d, b)]
        print(f"-- {g[s]['n']} {lu[s][3]}({pos.get(a)}) + {lu[s][4]}({pos.get(b)}): 함께 선발 {len(W)}경기" + (f", 마지막 {W[-1]['date'][5:]}" if W else " (처음 보는 짝)"))
        for nm, q in cut(W) if W else []: print(f"   {'전체' if nm == '시즌' else '마지막 ' + nm}: {team(q, t, F)}")
        if W: print("   상대: " + ", ".join(f"{d['date'][5:]} {'홈' if d['home'] == t else '원정'} {F.opp(d, t)} {F.mg(d, t):+d}" for d in W[-10:]))
        if o: print(f"   한 명만 선발 {len(o)}경기: {team(o, t, F)}"); print("   상대: " + ", ".join(f"{d['date'][5:]} {F.opp(d, t)} {F.mg(d, t):+d}({'·'.join(H.get(p['n'], p['n']) for p in five(d, t) if (pos.get(p['n']) or '')[-1:] == 'C' and p['n'] not in (a, b)) or '다른 센터 없음'})" for d in o[-6:]))
        v = [d for d in X if big(d, F.opp(d, t)) >= 2]
        print(f"   상대가 센터 둘을 선발로 낸 경기 {len(v)}번: {team(v, t, F)}" if v else "   상대가 센터 둘을 선발로 낸 경기 없음")
    print("  → eye.duel 에 적는다: recent(구간을 나란히 봤을 때 달라진 선수와 그 뜻), h·a(각 팀 4·5번 짝이 함께 나왔을 때 공수와 그날 상대), edge(h/a/=), why(어느 짝이 왜 나은가, 비슷하면 비슷하다), use(ml·ah·ou 와 급에 준 영향)")
