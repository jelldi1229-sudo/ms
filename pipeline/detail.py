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
def totals(g, A, rk, F):
    """[15 총점] 언오버를 가르는 것: 누가 속도를 정하나, 각 팀이 어디서 넣고 막히나, 최근 오버·언더가 진짜 변화인가 3점·자유투·연장·가비지 탓인가."""
    reg = lambda d, u: sum(v[u] for k, v in d["periods"].items() if k in "1234") if d.get("periods") else d["score"][u]
    ot = lambda d: max(0, len(d.get("periods") or {}) - 4); T = {t: X for t, X in A.items() if X}
    pct = {t: sum(d["ts"][t]["tpm"] for d in X) / max(1, sum(d["ts"][t]["tpa"] for d in X)) for t, X in T.items()}
    pace = lambda d: (d["ts"][d["home"]]["poss"] + d["ts"][d["away"]]["poss"]) / 2 * 48 / (48 + 5 * ot(d))
    luck = lambda d, u: 3 * (d["ts"][u]["tpm"] - pct.get(u, .355) * d["ts"][u]["tpa"])
    tv = g["m"]["lines"]["tv"]; av = lambda L, f: sum(map(f, L)) / len(L) if L else 0
    print(f"\n=== [15 총점] 기준점 {tv} — 결장이 득점과 실점을 각각 어떻게 바꿨는지, 두 팀 속도가 만나면 누구 속도가 되는지, 최근 합계에서 3점 운·연장·가비지를 뺀 뒤에도 같은 쪽인지 본다")
    for s in "ah":
        t, X = g[s]["k"], A[g[s]["k"]]; R = g[s].get("roster") or {}; en = {v[0]: n for n, v in R.items()}
        off = [en[x["n"]] for x in g[s]["inj"] if x["st"] == "결장" and x["n"] in en and (x.get("pts") or 0) >= 8]
        N = [d for d in X if not any(n in F.played(d, t) for n in off)]; lab = "지금 결장자가 모두 없던 경기"
        if len(N) < 3: N, lab = X[-5:], f"{lab} {len(N)}번뿐이라 최근 5경기로 대신 봄"
        o = lambda d: F.opp(d, t); tot = lambda d: reg(d, t) + reg(d, o(d)); lk = lambda d: luck(d, t) + luck(d, o(d))
        print(f"-- {g[s]['n']} ({lab}: {len(N)}경기, 뺀 선수 {[x['n'] for x in g[s]['inj'] if en.get(x['n']) in off]})")
        for k, L in (("시즌", X), ("지금 멤버", N), ("최근 5", X[-5:])):
            p = av(L, pace); print(f"  {k} {len(L)}: 4쿼터까지 {av(L, lambda d: reg(d, t)):.0f}점 넣고 {av(L, lambda d: reg(d, o(d))):.0f}점 줌, 합계 {av(L, tot):.0f} (3점을 시즌 수준으로 되돌리면 {av(L, lambda d: tot(d) - lk(d)):.0f}) | 속도 {p:.1f} | 자유투 시도 {av(L, lambda d: d['ts'][t]['fta']):.0f}-{av(L, lambda d: d['ts'][o(d)]['fta']):.0f} | 오버 {sum(F.ouu(d) == 1 for d in L)}번")
        fa, sl = [d for d in X if rk(o(d), "속도") <= 10], [d for d in X if rk(o(d), "속도") >= 21]
        print(f"  속도 {rk(t, '속도')}위: 빠른 팀(1~10위)과 만나면 {av(fa, pace):.1f} 합계 {av(fa, tot):.0f}, 느린 팀(21~30위)과 만나면 {av(sl, pace):.1f} 합계 {av(sl, tot):.0f}")
        ov, un = [d for d in N if F.ouu(d) == 1], [d for d in N if F.ouu(d) == -1]
        for k, L in (("오버 난 경기", ov), ("언더 난 경기", un)):
            if L: print(f"  {k} {len(L)}: {av(L, lambda d: reg(d, t)):.0f}-{av(L, lambda d: reg(d, o(d))):.0f} | 속도 {av(L, pace):.1f} | 우리 3점 {100*sum(d['ts'][t]['tpm'] for d in L)/max(1,sum(d['ts'][t]['tpa'] for d in L)):.0f}% 상대 3점 {100*sum(d['ts'][o(d)]['tpm'] for d in L)/max(1,sum(d['ts'][o(d)]['tpa'] for d in L)):.0f}% | 골밑 {av(L, lambda d: d['ts'][t]['paint']):.0f}-{av(L, lambda d: d['ts'][o(d)]['paint']):.0f} | 자유투 {av(L, lambda d: d['ts'][t]['ftm']+d['ts'][o(d)]['ftm']):.0f}개 | 턴오버 {av(L, lambda d: d['ts'][t]['tov']+d['ts'][o(d)]['tov']):.0f} | 공리 {av(L, lambda d: d['ts'][t]['oreb']+d['ts'][o(d)]['oreb']):.0f}")
        for d in N[-8:]:
            P = d.get("periods") or {}; m = sum(P[k][t] - P[k][o(d)] for k in "123") if all(k in P for k in "123") else 0
            print(f"    {d['date'][5:]} {'홈' if d['home'] == t else '원정'} {o(d)}(속도 {rk(o(d), '속도')}위 수비 {rk(o(d), '수비')}위) {reg(d, t)}-{reg(d, o(d))} 합계 {tot(d)} {'오버' if F.ouu(d) == 1 else '언더' if F.ouu(d) == -1 else '='} | 속도 {pace(d):.0f} | 3점 운 {luck(d, t):+.0f}/{luck(d, o(d)):+.0f} → 빼면 {tot(d) - lk(d):.0f}" + (" | 연장" if ot(d) else "") + (f" | 3쿼터까지 {m:+d}, 4쿼터 합계 {P['4'][t] + P['4'][o(d)]}" if abs(m) >= 15 else "") + (" | 백투백" if b2b(A, d, t) else "") + (" | 상대 백투백" if b2b(A, d, o(d)) else ""))
    q = [d for d in A[g["a"]["k"]] if g["h"]["k"] in d["teams"]]
    for d in q: print(f"-- 맞대결 {d['date'][5:]} 합계 {sum(reg(d, u) for u in d['teams'])} 속도 {pace(d):.0f} 3점 운 {sum(luck(d, u) for u in d['teams']):+.0f}" + (" 연장" if ot(d) else ""))
def roles(g, A, F):
    """[16 결장의 앞뒤] 빠진·불투명한 주요 선수마다 있을 때와 없을 때 공격·수비·골밑·속도·합계가 각각 어떻게 달라졌나."""
    reg = lambda d, u: sum(v[u] for k, v in d["periods"].items() if k in "1234") if d.get("periods") else d["score"][u]
    print("\n=== [16 결장의 앞뒤] 빠지면 득점이 준다고만 보지 않는다. 이 선수가 공격에서 하던 일(조립·득점·3점)과 수비에서 하던 일(골밑·앞선·리바운드)을 나눠, 우리 득점과 상대 득점이 각각 어디로 움직이는지 본다. 상대 세기·백투백·같이 빠진 선수 탓도 가린다")
    for s in "ah":
        t, X = g[s]["k"], A[g[s]["k"]]; en = {v[0]: n for n, v in (g[s].get("roster") or {}).items()}
        for x in g[s]["inj"]:
            n = en.get(x["n"])
            if not n or not (x["st"] == "결장" or "불투명" in x["st"]) or ((x.get("pts") or 0) < 10 and (x.get("min") or 0) < 20): continue
            on = [d for d in X if n in F.played(d, t)]; off = [d for d in X if d not in on]
            P = [p for d in on for p in d["ps"][t] if p["n"] == n]; m = lambda k: sum((p.get(k) or 0) for p in P) / max(1, len(P))
            print(f"-- {g[s]['n']} {x['n']}({x['st']}) {m('min'):.0f}분: 득점 {m('pts'):.1f} 어시스트 {m('ast'):.1f} 3점 {m('tpm'):.1f}/{m('tpa'):.1f} | 리바운드 {m('reb'):.1f} 스틸 {m('stl'):.1f} 블록 {m('blk'):.1f}")
            for lab, L in (("있을 때", on), ("없을 때", off)):
                if not L: print(f"   {lab} 0경기"); continue
                o = lambda d: F.opp(d, t); S = lambda f: sum(map(f, L)); k = len(L)
                a, b = S(lambda d: d["ts"][t]["poss"]), S(lambda d: d["ts"][o(d)]["poss"])
                print(f"   {lab} {k}경기 {F.wl(L, t)}: 100번 공격에 넣은 점수 {100*S(lambda d: d['score'][t])/a:.1f}, 내준 점수 {100*S(lambda d: d['score'][o(d)])/b:.1f} | 골밑 득점 {S(lambda d: d['ts'][t]['paint'])/k:.0f} 실점 {S(lambda d: d['ts'][o(d)]['paint'])/k:.0f} | 상대 3점 {100*S(lambda d: d['ts'][o(d)]['tpm'])/max(1,S(lambda d: d['ts'][o(d)]['tpa'])):.0f}% | 상대 공리 {S(lambda d: d['ts'][o(d)]['oreb'])/k:.0f} | 우리 턴오버 {S(lambda d: d['ts'][t]['tov'])/k:.0f} | 4쿼터까지 {S(lambda d: reg(d, t))/k:.0f}-{S(lambda d: reg(d, o(d)))/k:.0f} 합계 {S(lambda d: reg(d, t)+reg(d, o(d)))/k:.0f} | 오버 {sum(F.ouu(d) == 1 for d in L)}번")
def chain(g, A, F):
    """[17 연쇄] 이 팀이 이긴다면 → 핸디까지 나오나 → 그때 진 팀이 몇 점이면 기준점을 넘나."""
    import math
    reg = lambda d, u: sum(v[u] for k, v in d["periods"].items() if k in "1234") if d.get("periods") else d["score"][u]
    L = g["m"]["lines"]; hv, tv = L.get("hv"), L.get("tv")
    if hv is None or tv is None: return
    G = {d["id"] if "id" in d else (d["date"], d["home"]): d for X in A.values() for d in X}.values(); W = C = O = N = 0
    for d in G:
        c = F.cover(d, d["home"]); o = F.ouu(d)
        if not c or not c[0] or abs(abs(c[0]) - abs(hv)) > 1.5: continue
        f = d["home"] if c[0] < 0 else F.opp(d, d["home"]); m = F.mg(d, f)
        if m > 0:
            W += 1
            if m > abs(c[0]): C += 1; O += o == 1; N += bool(o)
    print(f"\n=== [17 연쇄] 승 → 핸디 → 언오버가 이어지는지 본다. 고리마다 이 경기의 이유가 있을 때만 잇고, 끊기면 거기서 멈춘다")
    print(f"리그 전체, 오늘과 비슷한 라인({max(.5, abs(hv)-1.5):g}~{abs(hv)+1.5:g})의 정배: 이긴 {W}경기 중 마핸까지 {C}번. 그 마핸 경기 중 오버 {O}/{N} (마핸이 나왔다고 저절로 오버나 언더가 되지 않는다)")
    for s in ("h", "a"):
        u = "a" if s == "h" else "h"; t, o = g[s]["k"], g[u]["k"]; line = hv if s == "h" else -hv; nm, on = g[s]["n"], g[u]["n"]
        def now(z):
            en = {v[0]: n for n, v in (g[z].get("roster") or {}).items()}; off = [en[x["n"]] for x in g[z]["inj"] if x["st"] == "결장" and x["n"] in en and (x.get("pts") or 0) >= 8]
            return [d for d in A[g[z]["k"]] if not any(n in F.played(d, g[z]["k"]) for n in off)]
        w = [d for d in A[t] if F.mg(d, t) > 0]; nw = [d for d in now(s) if F.mg(d, t) > 0]; no = now(u); lo = [d for d in no if F.mg(d, o) < 0]
        ok = lambda Q: f"{sum(F.mg(d, t) + line > 0 for d in Q)}/{len(Q)}"
        print(f"-- {nm} 승이라면 (라인 {line:+g}): 이긴 경기 중 오늘 라인을 넘긴 것 시즌 {ok(w)}, 지금 멤버 {ok(nw)}")
        base = max(1, math.floor(-line) + 1) if line < 0 else 1; row = []
        for m in sorted({base, 10, 15, 20}):
            if m < base: continue
            x = math.floor((tv - m) / 2) + 1; row.append(f"{m}점 차면 {on} {x}점({nm} {x + m})")
        print(f"   오버가 되려면: " + " · ".join(row))
        print(f"   {nm} 이긴 경기(지금 멤버, 4쿼터까지): " + (", ".join(f"{d['date'][5:]} {'홈' if d['home'] == t else '원정'} {reg(d, t)}-{reg(d, F.opp(d, t))}(합계 {reg(d, t) + reg(d, F.opp(d, t))})" for d in nw[-8:]) or "없음"))
        need = math.floor((tv - max(base, 10)) / 2) + 1
        print(f"   {on} 득점(지금 멤버): {[reg(d, o) for d in no[-10:]]} 중 {need}점 이상 {sum(reg(d, o) >= need for d in no[-10:])}번 | 진 경기만 {[reg(d, o) for d in lo[-8:]]}")
