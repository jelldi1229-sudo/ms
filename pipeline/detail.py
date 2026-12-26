"""흐름표에 붙는 자세한 자료(지침 00-1). python3 pipeline/flow.py D [경기id] 가 함께 출력한다.
선수 리그 순위 · 결장 선수가 없던 경기 · 홈/원정(시즌·최근5·진 경기 공통점) · 상대 유형별 전적(점수 차·장소) · 3점 상대 수준 · 가비지 · 라인 크기 · 키."""
import json, os, datetime as dt, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ESPN = {"GSW": "gs", "NOP": "no", "NYK": "ny", "SAS": "sa", "UTA": "utah", "WAS": "wsh"}
def league(G):
    """평균 18분, 15경기 이상 선수끼리 순위. (함수, 높을수록 좋은가)"""
    A = {}
    for d in G:
        for t in d["teams"]:
            for p in d["ps"][t]:
                if p["played"] and p["min"] > 0:
                    a = A.setdefault(p["n"], {"g": 0}); a["g"] += 1
                    for k in ("min", "pts", "reb", "ast", "tpm", "tpa", "fgm", "fga", "fta", "tov", "stl", "blk", "oreb"): a[k] = a.get(k, 0) + (p.get(k) or 0)
    n = max(len([d for d in G if t in d["teams"]]) for t in {t for d in G for t in d["teams"]})
    R = {k: a for k, a in A.items() if a["g"] >= min(15, n / 2) and a["min"] / a["g"] >= 18}
    pg = lambda k: (lambda a: a[k] / a["g"])
    F = {"득점": (pg("pts"), R), "효율(TS)": (lambda a: 100*a["pts"]/(2*(a["fga"]+.44*a["fta"]) or 1), R), "2점%": (lambda a: 100*(a["fgm"]-a["tpm"])/((a["fga"]-a["tpa"]) or 1), R),
         "3점%": (lambda a: 100*a["tpm"]/(a["tpa"] or 1), {k: a for k, a in R.items() if a["tpa"]/a["g"] >= 3}), "리바운드": (pg("reb"), R), "공격리바운드": (pg("oreb"), R),
         "어시스트": (pg("ast"), R), "스틸": (pg("stl"), R), "블록": (pg("blk"), R), "턴오버(많은 순)": (pg("tov"), R)}
    out = {}
    for k, (f, P) in F.items():
        v = sorted((f(a) for a in P.values()), reverse=True)
        for n_, a in P.items(): out.setdefault(n_, []).append(f"{k} {f(a):.1f}({v.index(f(a))+1}/{len(v)}위)")
    return out
def heights(t):
    try:
        q = json.load(urllib.request.urlopen(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{ESPN.get(t, t.lower())}/roster", timeout=10))
        return {a["displayName"]: round(float(a["height"]) * 2.54) for a in q["athletes"] if a.get("height")}
    except Exception: return {}
def absent(X, d, t, F):
    """그날 빠진 주축(그 전까지 11점 이상, 최근 15경기 안에 뛴 적 있음)."""
    P = [e for e in X[t] if e["date"] < d["date"]]; T = {}
    for e in P:
        for p in e["ps"][t]:
            if p["played"] and p["min"] > 0: T.setdefault(p["n"], []).append(p["pts"])
    now = F.played(d, t); late = {n for e in P[-15:] for n in F.played(e, t)}
    gone = {n for u in X if u != t for e in X[u] if e["date"] >= P[-1]["date"] for n in T if n in F.played(e, u)} if P else set()   # 이적한 선수는 결장이 아니다
    nm = lambda n: " ".join(n.split()[1:]) or n
    return [f"{nm(n)} {sum(v)/len(v):.0f}점" for n, v in T.items() if n not in now and n not in gone and n in late and len(v) >= 4 and sum(v)/len(v) >= 11]
def b2b(X, d, t): return any((dt.date.fromisoformat(d["date"]) - dt.date.fromisoformat(z["date"])).days == 1 for z in X[t])
def line(X, d, t, F, rk):
    o = F.opp(d, t); a, b = d["ts"][t], d["ts"][o]; c = F.cover(d, t); w = [F.mg(e, o) > 0 for e in X[o]]
    return (f"  {d['date'][5:]} {'홈' if d['home']==t else '원정'} {o}({sum(w)}승{len(w)-sum(w)}패) {d['score'][t]}-{d['score'][o]} ({F.mg(d,t):+d})" + (f" 라인{c[0]:+g} {'덮음' if c[1]>0 else '못덮음' if c[1]<0 else '적특'}" if c else "") +
            f" | 3점 {a['tpm']}/{a['tpa']} vs {b['tpm']}/{b['tpa']} 골밑 {a['paint']}-{b['paint']} 턴 {a['tov']}-{b['tov']} 공리 {a['oreb']}-{b['oreb']} 벤치 {a['bench']}-{b['bench']}" +
            (" 연장" if len(d.get("periods") or {}) > 4 else "") + (" 백투백" if b2b(X, d, t) else "") + (" 상대백투백" if b2b(X, d, o) else "") +
            "".join(f" | {k} 결장 {v}" for k, v in (("우리", absent(X, d, t, F)), ("상대", absent(X, d, o, F))) if v))
def show(g, s, A, Z, rk, LG, F, hts):
    t = g[s]["k"]; o = g["h" if s == "a" else "a"]["k"]; X = A[t]; R = g[s].get("roster") or {}; en = {v[0]: n for n, v in R.items()}; kor = {n: v[0] for n, v in R.items()}
    avg = lambda L, u: sum(d["score"][u if u == t else F.opp(d, t)] for d in L) / len(L) if L else 0
    print("[8 선수 수준] 리그 순위(평균 18분 이상 선수끼리) — 글에는 상위권/평균/하위권, 강점/약점으로 풀어 쓴다")
    st = [n for n in R if n in LG and (n in F.played(X[-1], t) or any(x["n"] == kor[n] for x in g[s]["inj"]))]
    for n in sorted(st, key=lambda n: -(R[n][1] or 0))[:11]:
        v = [[p for d in X[-k:] for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0] for k in (99, 10, 5)]
        tp = " → ".join(f"{sum(p['tpm'] for p in q)}/{sum(p['tpa'] for p in q)}" + (f"={100*sum(p['tpm'] for p in q)/sum(p['tpa'] for p in q):.0f}%" if sum(p['tpa'] for p in q) else "") for q in v)
        print(f"  {kor[n]} {str(hts.get(n) or '?')}cm | " + " · ".join(LG[n]) + f" | 3점 시즌→10→5경기 {tp}")
    for x in g[s]["inj"]:
        n = en.get(x["n"])
        if not n or (x.get("pts") or 0) < 8: continue
        out = F.absence(X, t, n)["out"]
        if out:
            print(f"[9 {x['n']}({x['st']}) 없던 경기 {len(out)}: {F.wl(out, t)}] 왜 이기고 졌는지, 앞뒤 경기와 상대가 어땠는지 본다"); [print(line(A, d, t, F, rk)) for d in out[-6:]]
    H = [d for d in X if (d["home"] == t) == (s == "h")]; nm = "홈" if s == "h" else "원정"
    print(f"[10 {nm}] 시즌 {F.wl(H, t)} 평균 {avg(H, t):.1f}-{avg(H, o):.1f} | 최근5 {F.wl(H[-5:], t)} 평균 {avg(H[-5:], t):.1f}-{avg(H[-5:], o):.1f} | 반대 장소 {F.wl([d for d in X if d not in H], t)}"); [print(line(A, d, t, F, rk)) for d in H[-5:]]
    W, L = [d for d in H if F.mg(d, t) > 0], [d for d in H if F.mg(d, t) < 0]
    for k, q in ((f"{nm} 이긴 경기", W), (f"{nm} 진 경기", L)):
        z = F.st(q, t) if q else None
        if z: print(f"  {k} {len(q)}: 평균 {avg(q, t):.0f}-{avg(q, o):.0f} | " + " ".join(f"{c}{z[c]:.1f}" for c in ("공격", "수비", "삼점", "상대삼점", "페인트", "페인트실점", "턴오버", "뺏기", "공리", "공리허용")) + f" | 백투백 {sum(b2b(A, d, t) for d in q)}번")
    print("[11 상대 유형별 전적] 오늘 상대가 상위 10위인 항목")
    for c, w in (("상대삼점", "3점 수비"), ("페인트실점", "골밑 수비"), ("수비", "수비 효율"), ("공격", "공격 효율"), ("삼점", "3점 성공률"), ("페인트", "골밑 득점"), ("뺏기", "턴오버 뺏기"), ("공리", "공격 리바운드"), ("속도", "빠르기")):
        if rk(o, c) <= 10:
            q = [d for d in X if rk(F.opp(d, t), c) <= 10]; r = [d for d in X if d not in q]
            print(f"  {w} 상위10(오늘 상대 {rk(o,c)}위) 상대 {F.wl(q, t)}, 나머지 {F.wl(r, t)} | " + ", ".join(f"{d['date'][5:]}{'홈' if d['home']==t else '원'} {F.opp(d,t)} {F.mg(d,t):+d}" for d in q))
    q = [d for d in X if rk(F.opp(d, t), "삼점") <= 10]
    print(f"[12 3점 수비 확인] 3점 성공률 상위10 팀 상대 {F.wl(q, t)} | " + ", ".join(f"{d['date'][5:]} {F.opp(d,t)} {d['ts'][F.opp(d,t)]['tpm']}/{d['ts'][F.opp(d,t)]['tpa']} {F.mg(d,t):+d}" for d in q[-8:]))
    ga = []
    for d in X:
        P = d.get("periods") or {}; e = F.opp(d, t)
        if all(k in P for k in "1234"):
            m = sum(P[k][t] - P[k][e] for k in "123")
            if abs(m) >= 15: ga.append(f"{d['date'][5:]} {e} {m:+d}→4쿼터 {P['4'][t]-P['4'][e]:+d}")
    print("[13 가비지] 15점 이상 벌어진 채 4쿼터: " + (", ".join(ga) or "없음"))
    ln = sorted(((F.cover(d, t)[0], F.cover(d, t)[1], F.mg(d, t)) for d in X if F.cover(d, t)), key=lambda q: q[0])
    print("[14 라인 크기별] " + " ".join(f"{a:+g}{'O' if b > 0 else 'X' if b < 0 else '='}({m:+d})" for a, b, m in ln))
