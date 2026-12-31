"""[30 흐름 판독] 직전·2·3·4·5·10·15경기와 시즌을 다 훑어 흐름에 이름을 붙인다(지침 원문 30). [31 외곽 조건] 3점이 평소만큼·잘·안 들어갈 때의 그림.
이름: 상승세(3경기도 10경기도 시즌보다 위) 하락세(둘 다 아래) 반짝(3경기만 위) 주춤(3경기만 아래) 꾸준. check_talk 가 글과 대조한다. flow.py 가 부른다."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); K = (1, 2, 3, 4, 5, 10, 15)
NM = {1: "직전", 2: "2", 3: "3", 4: "4", 5: "5", 10: "10", 15: "15", 0: "시즌"}
LOW = {"실책", "반칙", "수비", "상대 3점", "골밑 실점", "속공 실점", "상대 자유투"}   # 적을수록 좋은 것. 이름표는 늘 "좋아지는 쪽"이 상승세다(속도·합계는 늘면 상승세)
PC = {"야투", "3점", "2점", "상대 3점", "공격 리바운드율", "수비 리바운드율"}
def lab(k, v, a, b): return label({w: -x if x is not None else None for w, x in v.items()} if k in LOW else v, a, b)
def label(v, up3, up10):
    """v: {1:..,10:..,0:시즌}. up3·up10 은 3경기·10경기가 시즌에서 벗어났다고 보는 폭."""
    if any(v.get(k) is None for k in (0, 3, 10)): return None
    a, b = v[3] - v[0], v[10] - v[0]
    if a >= up3: return "상승세" if b >= up10 else "반짝"
    if a <= -up3: return "하락세" if b <= -up10 else "주춤"
    return "꾸준"
def player(X, t, n):
    q = [p for d in X for p in d["ps"][t] if p["n"] == n and p.get("played") and p["min"] > 0]; o = {}
    if len(q) < 11: return None
    W = {**{k: q[-k:] for k in K if len(q) >= k}, 0: q}; s = lambda z, k: sum(p.get(k) or 0 for p in z)
    av = lambda k: {w: s(z, k) / len(z) for w, z in W.items()}
    rt = lambda a, b, m: {w: (100 * s(z, a) / s(z, b) if s(z, b) >= (m if w in (0, 10) else 1) else None) for w, z in W.items()}
    p = av("pts"); o["득점"] = (p, label(p, max(3, .18 * p[0]), max(1.5, .09 * p[0])))
    f = rt("fgm", "fga", 30); o["야투"] = (f, label(f, 6, 3))
    a = av("fga"); o["슛 시도"] = (a, label(a, max(2, .18 * a[0]), max(1, .09 * a[0])))
    h = rt("tpm", "tpa", 20)
    if s(W[3], "tpa") >= 8 and s(q, "tpa") >= 50: o["3점"] = (h, label(h, 8, 3)); c = av("tpa"); o["3점 시도"] = (c, label(c, max(1.5, .2 * c[0]), max(.8, .1 * c[0])))
    def cnt(nm, ks, f3, f10):
        r = {w: sum(s(z, k) for k in ks) / len(z) for w, z in W.items()}; o[nm] = (r, lab(nm, r, max(f3, .25 * r[0]), max(f10, .12 * r[0])))
    cnt("리바운드", ["reb"], 2, 1); cnt("어시스트", ["ast"], 1.5, .8); cnt("실책", ["tov"], 1, .5); cnt("자유투 시도", ["fta"], 1.5, .8); cnt("스틸+블록", ["stl", "blk"], 1, .5); cnt("반칙", ["pf"], 1, .5); cnt("출전시간", ["min"], 4, 2)
    o["_raw"] = {w: (s(z, "tpm"), s(z, "tpa")) for w, z in W.items()}
    return o
def team(X, t, opp):
    W = {**{k: X[-k:] for k in K if len(X) >= k}, 0: X}; o = {}
    def cal(f): return {w: f(z) for w, z in W.items()}
    S = lambda z, k: sum(d["ts"][t][k] or 0 for d in z); R = lambda z, k: sum(d["ts"][opp(d, t)][k] or 0 for d in z)
    ps = lambda z: (S(z, "poss") + R(z, "poss")) / 2
    o["공격"] = cal(lambda z: 100 * S(z, "pts") / ps(z)); o["수비"] = cal(lambda z: 100 * R(z, "pts") / ps(z)); o["3점"] = cal(lambda z: 100 * S(z, "tpm") / S(z, "tpa")); o["상대 3점"] = cal(lambda z: 100 * R(z, "tpm") / R(z, "tpa"))
    n = lambda z: len(z); P = lambda f, k: cal(lambda z: f(z, k) / n(z))
    o["2점"] = cal(lambda z: 100 * (S(z, "fgm") - S(z, "tpm")) / (S(z, "fga") - S(z, "tpa"))); o["3점 시도"] = P(S, "tpa"); o["속도"] = cal(lambda z: ps(z) / n(z))
    o["골밑 득점"] = P(S, "paint"); o["골밑 실점"] = P(R, "paint"); o["속공 득점"] = P(S, "fb"); o["속공 실점"] = P(R, "fb"); o["벤치 득점"] = P(S, "bench"); o["어시스트"] = P(S, "ast"); o["실책"] = P(S, "tov"); o["끌어낸 실책"] = P(R, "tov"); o["자유투 득점"] = P(S, "ftm"); o["상대 자유투"] = P(R, "ftm")
    o["공격 리바운드율"] = cal(lambda z: 100 * S(z, "oreb") / (S(z, "oreb") + R(z, "dreb"))); o["수비 리바운드율"] = cal(lambda z: 100 * S(z, "dreb") / (S(z, "dreb") + R(z, "oreb")))
    o["합계"] = cal(lambda z: (S(z, "pts") + R(z, "pts")) / n(z)); o["점수 차"] = cal(lambda z: (S(z, "pts") - R(z, "pts")) / n(z))
    U = {"합계": (8, 4), "점수 차": (6, 3), "3점 시도": (4, 2), "속도": (3, 1.5), "골밑 득점": (6, 3), "골밑 실점": (6, 3), "속공 득점": (4, 2), "속공 실점": (4, 2), "벤치 득점": (7, 3.5), "어시스트": (4, 2), "실책": (3, 1.5), "끌어낸 실책": (3, 1.5), "자유투 득점": (4, 2), "상대 자유투": (4, 2)}
    return {k: (v, lab(k, v, *U.get(k, (5, 2.5)))) for k, v in o.items()}
def read(g, s, X, F, names):
    """한 팀: 팀 흐름과 선수별 흐름. names: 한국 이름 → 영어 이름."""
    t = g[s]["k"]; return {"team": team(X, t, F.opp), "p": {ko: r for ko, en in names.items() for r in [player(X, t, en)] if r}}
def cond(X, t, opp):
    """3점 성공률이 시즌 평균 이상·미만인 경기의 결과. 어느 팀이나 넣으면 이긴다. 그 차이가 큰 팀일수록 조건이 승부처다."""
    a = sum(d["ts"][t]["tpm"] for d in X) / sum(d["ts"][t]["tpa"] for d in X); H = [d for d in X if d["ts"][t]["tpm"] / d["ts"][t]["tpa"] >= a]; L = [d for d in X if d not in H]
    m = lambda z: [d["ts"][t]["pts"] - d["ts"][opp(d, t)]["pts"] for d in z]
    return a, m(H), m(L)
def fmt(v, pc=""): return " · ".join(f"{NM[w]} {v[w]:.0f}{pc}" for w in (*K, 0) if v.get(w) is not None)
def show(g, A, F, lu=None):
    import duel
    print("\n=== [30 흐름 판독] 구간 하나를 골라 말하지 않는다. 직전부터 시즌까지 다 훑고 흐름으로 읽는다. 상승세·하락세는 근거로 쓰고(하락세만으로 핸디·언오버를 고르지 않는다, 원문 32), 반짝·주춤은 참고로만 쓴다. 3점만이 아니라 선수·팀 스탯 전부 같은 방식이다. 이름표는 좋아지는 쪽이 상승세다(수비가 상승세면 덜 내준다는 뜻). (검산: 3점 상승세 선수의 다음 경기는 시즌보다 1.5%p 높았고, 반짝은 시즌으로 돌아갔다). 시도가 늘었는지도 본다. 글에 쓴 흐름은 eye.form 에 적는다(원문 30)")
    for s in "ha":
        t = g[s]["k"]; X = A[t]; print(f" {g[s]['n']} 최근 열다섯 경기 실제 점수(왼쪽이 오래된 경기, 글에 적는다 원문 33): 득점 {[d['score'][t] for d in X[-15:]]} | 두 팀 합계 {[sum(d['score'].values()) for d in X[-15:]]}" + "".join(f" | {d['date'][5:]} 연장" for d in X[-15:] if len(d.get("periods") or {}) > 4)); en = duel.names(g, s, X); I = {x["n"] for x in g[s]["inj"] if x["st"] == "결장"}; q = {}
        for d in X[-10:]:
            for p in d["ps"][t]:
                if p.get("played"): q[p["n"]] = q.get(p["n"], 0) + p["min"]
        N = {ko: e for ko, e in en.items() if q.get(e, 0) >= 120 and ko not in I and ko in [v[0] for v in g[s]["roster"].values()]}; R = read(g, s, X, F, N)
        print(f"-- {g[s]['n']} 팀: " + "\n     ".join(f"{k} [{l}] {fmt(v)}" for k, (v, l) in R["team"].items() if l != "꾸준") + "\n     꾸준: " + ", ".join(f"{k} {v[0]:.0f}" for k, (v, l) in R["team"].items() if l == "꾸준"))
        for ko, r in R["p"].items():
            star = "*" if ko in [x.split("(")[0] for x in (lu or {}).get(s) or []] else " "; z = [f"{k} [{l}] {fmt(v, '%' if k in PC else '')}" for k, (v, l) in ((k, x) for k, x in r.items() if k != "_raw") if l and (l != "꾸준")]
            if z: print(f"  {star}{ko}: " + " | ".join(z) + (" | 3점 개수 " + " ".join(f"{NM[w]}:{a}/{b}" for w, (a, b) in r["_raw"].items()) if any("3점 [" in y for y in z) else ""))
            elif star == "*": print(f"  *{ko}: 모두 꾸준 | 득점 {fmt(r['득점'][0])}")
    print("=== [31 외곽 조건] '외곽만 터져 준다면'을 붙일 때 본다. 매치업에서 앞선 다음에 붙이는 조건이다")
    for s in "ha":
        t = g[s]["k"]; a, H, L = cond(A[t], t, F.opp); w = lambda z: f"{sum(x > 0 for x in z)}승{sum(x < 0 for x in z)}패 {sum(z)/max(1, len(z)):+.1f}"
        print(f"  {g[s]['n']}: 3점이 시즌 평균 {100*a:.1f}% 이상 {w(H)} | 미만 {w(L)} | 최근 10경기 중 이상 {sum(d['ts'][t]['tpm']/d['ts'][t]['tpa'] >= a for d in A[t][-10:])}번")
    print("  → eye.form = [{\"who\": 선수나 팀 이름, \"stat\": 위 항목 이름, \"flow\": 위 이름표, \"q\": 글의 문장 그대로, \"use\": [\"ml\",\"ah\",\"ou\"] 중 근거로 쓴 것(참고면 빈 목록), \"so\": 매치업과 합치면 무엇이 되나}] 를 두 팀 다, 세 개 이상")
