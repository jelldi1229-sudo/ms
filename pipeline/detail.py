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
    """[17 연쇄] 요소로 그린 경기 그림이 승 → 점수 차 → 총점으로 이어질 때 필요한 점수 계산. 승·핸디·언오버 전적은 일부러 안 보여 준다(사용자 지시)."""
    import math
    L = g["m"]["lines"]; hv, tv = L.get("hv"), L.get("tv")
    if hv is None or tv is None: return
    def now(z):
        en = {v[0]: n for n, v in (g[z].get("roster") or {}).items()}; off = [en[x["n"]] for x in g[z]["inj"] if x["st"] == "결장" and x["n"] in en and (x.get("pts") or 0) >= 8]
        X = A[g[z]["k"]]; N = [d for d in X if not any(n in F.played(d, g[z]["k"]) for n in off)]; return (N, "지금 멤버") if len(N) >= 3 else (X[-5:], "최근 5경기")
    S = {z: F.st(now(z)[0], g[z]["k"]) for z in "ah"}; p = (S["a"]["속도"] + S["h"]["속도"]) / 2
    print("\n=== [17 연쇄] 위에서 찾은 요소(상성·결장·속도) 때문에 이 팀이 이긴다면 어떤 모습으로 이기나 → 그 모습이면 점수 차가 벌어지나 → 그 점수 차에서 누가 몇 점을 넣어야 기준점을 넘나. 전적 횟수로 잇지 않는다")
    for z, u in (("a", "h"), ("h", "a")):
        print(f"  {g[z]['n']} ({now(z)[1]} {len(now(z)[0])}경기): 100번 공격에 {S[z]['공격']:.0f}점, 상대는 100번에 {S[u]['수비']:.0f}점 내줌 → 한 경기 공격 {p:.0f}번이면 {S[z]['공격']*p/100:.0f}점과 {S[u]['수비']*p/100:.0f}점 (오늘 상성·결장으로 위인지 아래인지 판단)")
    for s, u in (("h", "a"), ("a", "h")):
        line = hv if s == "h" else -hv; base = math.floor(-line) + 1 if line < 0 else 1
        print(f"  {g[s]['n']} 승이면 기준점 {tv} 넘기려면: " + " · ".join(f"{m}점 차 → {g[u]['n']} {(x := math.floor((tv - m) / 2) + 1)}점, {g[s]['n']} {x + m}점" for m in sorted({base, 10, 15}) if m >= base))
def slots(g, A, F):
    """[18 포지션] 1~5번 맞대결과 1·2번 스타일. 매 경기 다섯 자리를 모두 글에 쓴다(원문 12)."""
    nx = (g["m"].get("pa") or {}).get("nx") or {}; Q = {z: ((nx.get(z) or {}).get("sc") or {}).get("slots") or [] for z in "ha"}
    if not (Q["h"] and Q["a"]): return
    pos = lambda v: "" if not v else "상위권" if v[0] <= v[1] / 4 else "중상위권" if v[0] <= v[1] / 2 else "중하위권" if v[0] <= v[1] * 3 / 4 else "하위권"
    HT = {n: h for z in "ha" for n, h in heights(g[z]["k"]).items()}
    def one(x):
        r = x.get("rk") or {}; en = next((n for z in "ha" for n, v in (g[z].get("roster") or {}).items() if v[0] == x["n"]), None)
        P = [p for d in {(d["date"], d["home"]): d for X in A.values() for d in X}.values() for t in d["teams"] for p in d["ps"][t] if p["n"] == en and p["played"] and p["min"] > 0]; m, a = sum(p["tpm"] for p in P), sum(p["tpa"] for p in P)
        tp = f"{m}/{a}({100*m/a:.0f}%)" if a else "안 던짐"   # 화면용 slots.tp 는 반올림 오차가 커서 박스스코어로 다시 센다
        return f"{x['n']}({x.get('grp')} {HT.get(en, '?')}cm{' 결장 — 실제 선발로 바꿔 본다' if x.get('out') else ''}) {x['min']}분 득점 {x['pts']}{pos(r.get('pts'))} 어시 {x['ast']}{pos(r.get('ast'))} 리바 {x['reb']}{pos(r.get('reb'))} 스틸 {x['stl']} 블록 {x['blk']} 3점 {tp}"
    print("\n=== [18 포지션] 1번부터 5번까지 어디서 차이가 나나, 1·2번이 어떤 스타일이고 상대 수비가 그 스타일을 막나. 매 경기 다섯 자리를 모두 쓰고 합쳐서 결론을 낸다(지침 원문 12). eye.slots 에 적는다. 자리는 예상 선발 순서라 실제로 누가 공을 쥐고 누가 누구를 막는지 확인한다")
    for i in range(min(len(Q["h"]), len(Q["a"]))): print(f"  {i+1}번 {g['h']['n']} {one(Q['h'][i])}\n      {g['a']['n']} {one(Q['a'][i])}")
    for z in "ha":
        t = g[z]["k"]; ko = {n: v[0] for n, v in (g[z].get("roster") or {}).items()}
        for d in A[t][-2:]: print(f"  {g[z]['n']} 최근 실제 선발 {d['date'][5:]}: " + ", ".join(f"{ko.get(p['n'], p['n'])} {p['min']:.0f}분 {p['pts']}점" for p in d["ps"][t] if p.get("starter")))
    K = {"pnr": "픽앤롤 공격", "iso": "1대1", "spot": "받아서 쏘는 슛", "offscreen": "스크린 받고 쏘는 슛", "trans": "속공", "roll": "골밑으로 구르는 빅맨"}
    for z, u in (("h", "a"), ("a", "h")):
        gd = nx[z].get("gd") or {}; D = ((nx[u].get("gd") or {}).get("tdef")) or {}
        for k, lab in (("pg", "공 다루는 1번"), ("sg", "2번")):
            x = gd.get(k)
            if x: print(f"  {g[z]['n']} {lab} {x.get('ko') or x['n']}{'(결장)' if x.get('out') else ''}: {x['type']} | 어시/턴오버 {x['ast']}/{x['tov']}, 공격을 끝낸 것 중 턴오버 {x['tovp']}%, 3점 비중 {100*x['tpar']:.0f}% | 최근10 득점 {x['l10']['pts']} 어시 {x['l10']['ast']} 턴오버 {x['l10']['tov']} | {'; '.join((x.get('style') or []) + (x.get('good') or []) + [f'약점: {b}' for b in x.get('bad') or []])}")
        if D: print(f"    상대 {g[u]['n']} 수비가 막는 정도(100이면 리그 최고, 0이면 최악, 경기 전 받은 자료라 날짜 확인): " + ", ".join(f"{K[k]} {v[2]}" for k, v in D.items() if k in K))
def perim(g, A, F):
    """[19 외곽 수비] 3점을 못 던지게 하는 것(시도)과 던져도 안 들어가는 것(성공률)을 나눠 본다."""
    T = list(A); own = {t: sum(d["ts"][t]["tpa"] for d in A[t]) / len(A[t]) for t in T}; V = {}
    for t in T:
        X = A[t]; o = lambda d: d["ts"][F.opp(d, t)]; m, a = sum(o(d)["tpm"] for d in X), sum(o(d)["tpa"] for d in X)
        V[t] = dict(cut=sum(o(d)["tpa"] - own[F.opp(d, t)] for d in X) / len(X), pct=100 * m / a, made=m / len(X), att=a / len(X))
    rk = lambda t, k: 1 + sum(V[x][k] < V[t][k] for x in T)
    print("\n=== [19 외곽 수비] 순위는 작을수록 잘 막음. 시도를 줄이는 힘은 비교적 이어지지만, 상대 성공률은 운이 많이 섞여 시즌 전반과 후반이 거의 안 이어진다. 성공률 순위 하나로 외곽 수비가 좋다 나쁘다 하지 않는다")
    for s in "ha":
        t = g[s]["k"]; v = V[t]
        print(f"  {g[s]['n']}: 상대가 평소보다 {v['cut']:+.1f}개 던짐({rk(t, 'cut')}위) | 경기당 {v['att']:.1f}개 허용 | 성공률 {v['pct']:.1f}%({rk(t, 'pct')}위) | 들어간 개수 {v['made']:.1f}개({rk(t, 'made')}위) || 우리 공격은 평소 {own[t]:.1f}개 던짐")
def remain(g, A, F):
    """[20 남은 라인업] 빠진 선수가 아니라 남은 선수와 벤치. 많이 뛴 날 무엇을 했는지, 시즌 3점이 얼마인지까지."""
    print("\n=== [20 남은 라인업] 빠진 점수만 세지 않는다. 남은 선발과 벤치 중 누가 공을 풀고, 넣고, 막나. 평균이 낮아도 '많이 뛴 날'과 시즌 3점을 본다. eye.gap 에 적는다")
    print("  (이번 시즌 478경기를 센 것, 12/28까지: 17점 이상 넣던 선수가 새로 빠진 97경기는 오버 50·언더 47. 그 팀 득점은 100번에 0.2점 줄었고 실점이 2.5점 늘었다. 수비가 좋던 선수가 새로 빠진 36경기도 오버 17·언더 19. 결장만으로는 어느 쪽도 아니다)")
    for s in "ah":
        t, X = g[s]["k"], A[g[s]["k"]]; ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}; en = {v: n for n, v in ko.items()}
        out = {en[x["n"]]: x for x in g[s]["inj"] if x["n"] in en and (x["st"] == "결장" or "불투명" in x["st"])}
        key = [n for n, x in out.items() if (x.get("pts") or 0) >= 10 or (x.get("min") or 0) >= 20]
        if not key: continue
        now = [n for n in key if F.played(X[-1], t) & {n} or (len(X) > 1 and F.played(X[-2], t) & {n})]
        print(f"-- {g[s]['n']}: 빠짐·불투명 {', '.join(ko[n] for n in key)} | 새로 빠진 쪽 {', '.join(ko[n] for n in now) or '없음(이미 이 선수들 없이 뛰어 왔다)'}")
        star = max(now or key, key=lambda n: out[n].get("pts") or 0); N = [d for d in X if star not in F.played(d, t)]
        if N: print(f"   {ko[star]} 없던 {len(N)}경기 벤치 득점 {sum(d['ts'][t]['bench'] for d in N)/len(N):.0f}, 시즌 {sum(d['ts'][t]['bench'] for d in X)/len(X):.0f}")
        L = []
        for n in ko:
            if n in out: continue
            V = [(d, p) for d in X for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0]
            if len(V) < 3: continue
            a = lambda W, k: sum((p.get(k) or 0) for _, p in W) / len(W); m = a(V, "min"); L.append((sum(p["min"] for _, p in V[-5:]) / len(V[-5:]), n, V, m, a))
        for l5, n, V, m, a in sorted(L, key=lambda z: -z[0])[:11]:
            B = [v for v in V if v[1]["min"] >= max(22, m + 5)]; W = [v for v in V if star not in F.played(v[0], t)]; tm, ta = sum(p["tpm"] for _, p in V), sum(p["tpa"] for _, p in V)
            f = lambda lab, U: f" | {lab} {len(U)}번 {a(U,'min'):.0f}분 {a(U,'pts'):.1f}점 {a(U,'ast'):.1f}어시" if U else ""
            print(f"   {ko[n]}: 시즌 {m:.0f}분 {a(V,'pts'):.1f}점 {a(V,'ast'):.1f}어시 스틸+블록 {a(V,'stl')+a(V,'blk'):.1f} 3점 {tm}/{ta}{f'({100*tm/ta:.0f}%)' if ta else ''} | 최근5 {a(V[-5:],'min'):.0f}분 {a(V[-5:],'pts'):.1f}점{f('평소보다 많이 뛴 날', B)}{f(ko[star]+' 없던 날', W) if W and len(W) < len(V) else ''}")
def shape(g, A, F, lu=None):
    """[21 라인업 성격] 오늘 선발 다섯의 실제 유형과 조합. 번호가 아니라 그 선수가 무슨 일을 하는지, 투빅·스몰·쓰리가드인지, 누가 대신 들어왔는지."""
    print("\n=== [21 라인업 성격] 번호는 이름표일 뿐이다. 실제로 공을 푸는 선수, 골밑을 지키는 선수가 누구인지, 큰 선수가 둘인지(투빅) 하나도 없는지(스몰) 가드가 셋인지, 누가 빠져 누가 들어왔고 조합이 어떻게 달라졌는지 본다. 조합은 참고 정도다(지침 원문 14). 성적이 좋아도 나빠도 그날 상대의 상태부터 본다. 승패 숫자로 픽이나 확신을 바꾸지 않는다. 라인업이 만드는 실제 싸움이 픽을 바꿀 만큼 강하면 근거로 쓴다(원문 17). eye.shape 에 적는다")
    print("  (이번 시즌 선발을 센 것, 12/28까지: 가드 셋 이상 345번 오버 172·언더 173, 센터 둘 53번 오버 29·언더 24, 센터 없음 243번 오버 111·언더 132. 리바운드와 3점 시도도 평소와 거의 같았다. 이름표만으로는 아무 쪽도 아니다. 거기 들어간 선수가 무엇을 하는 선수이고 오늘 상대가 그걸 어떻게 받느냐로 판단한다)")
    for s in "ha":
        t, X = g[s]["k"], A[g[s]["k"]]; ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}; en = {v: n for n, v in ko.items()}
        for k_, v_ in json.load(open(f"{ROOT}/model/names_ko.json")).items():   # 로스터에 영어로만 있는 선수
            if isinstance(v_, str) and any(p["n"] == k_ for d in X[-10:] for p in d["ps"][t]): en.setdefault(v_, k_); ko.setdefault(k_, v_)
        N = [en.get(n.split("(")[0]) for n in (lu or {}).get(s) or []]
        if len(N) != 5 or None in N: print(f"-- {g[s]['n']}: 선발 다섯을 eye.lineup 에 로스터 이름으로 적은 뒤 다시 돌린다 {(lu or {}).get(s)}"); continue
        outs = {x["n"] for x in g[s]["inj"] if x["st"] == "결장"}; H = heights(t); R = []
        if any(ko[n] in outs or n in outs for n in N): print(f"-- {g[s]['n']}: 선발 다섯 중 {', '.join(ko[n] for n in N if ko[n] in outs or n in outs)} 이(가) 결장 — 실제 나올 선수를 정해 eye.lineup 을 고친다(안 정해졌으면 안 정해졌다고 쓴다)")
        for n in N:
            V = [(d, p) for d in X for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0]
            a = lambda W, k: sum((p.get(k) or 0) for _, p in W) / max(1, len(W)); R.append((n, V, a, H.get(n) or 0, (V[-1][1].get("pos") if V else "") or ""))
        hs = [r[3] for r in R if r[3]]; big = [r for r in R if r[3] >= 208 or r[4] == "C"]; gd = [r for r in R if "G" in r[4]]; ban = [r for r in R if r[1] and r[2](r[1], "tpa") >= 2.5 and sum(p["tpm"] for _, p in r[1]) / max(1, sum(p["tpa"] for _, p in r[1])) >= .33]
        kind = " · ".join(x for x in (f"큰 선수 {len(big)}명({'투빅 후보' if len(big) >= 2 else '센터 하나' if big else '스몰라인업 후보'})", f"가드 {len(gd)}명({'쓰리가드 후보' if len(gd) >= 3 else '보통' if len(gd) == 2 else '가드가 적음'})", f"바깥을 열어 주는 선수 {len(ban)}명({', '.join(ko[r[0]] for r in ban)})") if x)
        print(f"-- {g[s]['n']} 평균 키 {sum(hs)/max(1,len(hs)):.0f}cm | {kind}")
        for n, V, a, h, pos in R:
            if not V: print(f"   {ko[n]} 기록 없음"); continue
            st5 = sum(bool(p.get("starter")) for _, p in V); L5 = V[-5:]
            print(f"   {ko[n]} {pos} {h or '?'}cm 선발 {st5}/{len(V)}경기{' ← 원래 벤치에서 나오던 선수' if st5 < len(V)/2 else ''}: 시즌 {a(V,'min'):.0f}분 {a(V,'pts'):.1f}점 {a(V,'ast'):.1f}어시 {a(V,'reb'):.1f}리바(공리 {a(V,'oreb'):.1f}) 블록 {a(V,'blk'):.1f} 3점시도 {a(V,'tpa'):.1f} → 최근5 {a(L5,'min'):.0f}분 {a(L5,'pts'):.1f}점 {a(L5,'ast'):.1f}어시 {a(L5,'reb'):.1f}리바 3점 {sum(p['tpm'] for _,p in L5)}/{sum(p['tpa'] for _,p in L5)}")
        G_ = [r for r in R if r[1] and "G" in r[4]]; oth = [r for r in R if r[1] and "G" not in r[4]]
        load = lambda r: r[2](r[1], "fga") + .44 * r[2](r[1], "fta") + r[2](r[1], "tov") + r[2](r[1], "ast")
        if G_: m_ = max(G_, key=load); print(f"   메인 핸들러 후보(가드 중 공을 가장 많이 쓰는 쪽): {ko[m_[0]]} 어시 {m_[2](m_[1],'ast'):.1f} 실책 {m_[2](m_[1],'tov'):.1f}. 어시스트가 많다고 포워드·센터를 메인 핸들러로 쓰지 않는다. 뉴스와 [18]의 볼 소유로 확인한다")
        h_ = [r for r in oth if r[2](r[1], "ast") >= 3.5]
        if h_: print("   옆에서 풀어 주는 포워드·센터(핸들러와 다르다): " + ", ".join(f"{ko[r[0]]} 어시 {r[2](r[1],'ast'):.1f}" for r in h_))
        want = "GGFFC"; full = {"G": "가드", "F": "포워드", "C": "센터"}; odd = []
        for z, (r, w) in enumerate(zip(R, want)):
            q = r[4][-1:] or "?"
            if q == w or q == "?": continue
            hint = {("F", "G"): "포워드 자리에 가드. 슛과 공격을 노린 것인지, 사람이 없어서인지. 날개 수비와 리바운드는", ("G", "F"): "가드 자리에 포워드. 키와 수비를 얻고 볼 운반과 슛은", ("F", "C"): "파워포워드 자리에 센터. 투빅이라 골밑과 리바운드를 얻고 외곽 간격과 바깥 수비는", ("C", "F"): "센터 자리에 포워드. 스몰라인업이라 속도와 간격을 얻고 골밑과 리바운드는"}.get((w, q), "자리와 원래 포지션이 다름. 무엇이")
            odd.append(f"{z+1}번 {ko[r[0]]}(원래 {full.get(q, q)}, {r[3] or '?'}cm, 3점시도 {r[2](r[1],'tpa'):.1f}·블록 {r[2](r[1],'blk'):.1f}): {hint} 어떻게 되나")
        print("   ★ 번호와 원래 포지션이 다른 자리: " + (" / ".join(odd) if odd else "없음(번호대로)"))
        def tot(names):
            V = {n: [p for d in X for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0] for n in names}; c = lambda k: sum(36 * sum((p.get(k) or 0) for p in v) / max(1, sum(p["min"] for p in v)) for v in V.values() if v)
            return f"리바 {c('reb'):.1f}(공리 {c('oreb'):.1f}) 3점 {c('tpm'):.1f}/{c('tpa'):.1f}({100*c('tpm')/max(1,c('tpa')):.0f}%) 득점 {c('pts'):.0f} 어시 {c('ast'):.0f} 실책 {c('tov'):.1f} 블록 {c('blk'):.1f} 스틸 {c('stl'):.1f}"
        print(f"   오늘 다섯의 36분당 합: {tot(N)}")
        five = lambda d: {p["n"] for p in d["ps"][t] if p.get("starter")}; same = [d for d in X if five(d) == set(N)]
        print(f"   이 다섯이 함께 선발인 경기 {len(same)}번 {F.wl(same, t) if same else '(처음 보는 조합)'}" + (": " + ", ".join(f"{d['date'][5:]} {F.opp(d, t)} {F.mg(d, t):+d}" for d in same[-12:]) if same else ""))
        def ctx(d):   # 그 결과가 나온 날 상대와 우리 상태. 조합이 좋아서인지 상대가 나빠서인지 가린다
            o = F.opp(d, t); Y = A[o]; prev = [e for e in Y if e["date"] < d["date"]]; mine = [e for e in X if e["date"] < d["date"]]
            rest = lambda W: (dt.date.fromisoformat(d["date"]) - dt.date.fromisoformat(W[-1]["date"])).days - 1 if W else 9
            b2b = lambda W, u: ("백투백" + ("(원정→원정)" if W[-1]["home"] != u and d["home"] != u else "(홈→원정)" if d["home"] != u else "")) if rest(W) == 0 else f"{min(rest(W), 9)}일 쉼"
            S = {}
            for e in Y:
                for p in e["ps"][o]:
                    if p["played"] and p["min"] > 0: S.setdefault(p["n"], []).append((e["date"], p["pts"]))
            pl = F.played(d, o); miss = [(n.split()[-1], sum(x for _, x in v) / len(v)) for n, v in S.items() if n not in pl and len(v) >= 5 and v[0][0] < d["date"] and sum(x for _, x in v) / len(v) >= 12]
            W = [F.mg(e, o) > 0 for e in Y]; u, w = d["ts"][t], d["ts"][o]
            sp = lambda q, z: sum(e["ts"][q]["tpm"] for e in A[q]) / max(1, sum(e["ts"][q]["tpa"] for e in A[q]))
            luck = 3 * ((u["tpm"] - sp(t, 0) * u["tpa"]) - (w["tpm"] - sp(o, 0) * w["tpa"]))
            return f"{d['date'][5:]} {'홈' if d['home'] == t else '원정'} {o}({sum(W)}-{len(W) - sum(W)}) {F.mg(d, t):+d}점 | 상대 {b2b(prev, o)}, 우리 {b2b(mine, t)} | 상대 결장 {', '.join(f'{n} {v:.0f}점' for n, v in sorted(miss, key=lambda z: -z[1])) or '없음'} | 두 팀 3점을 시즌만큼 넣었다면 {F.mg(d, t) - luck:+.0f}점"
        if same:
            print("   ↓ 그 결과가 나온 날의 상태(상대가 약했나, 백투백이었나, 주축이 빠졌나, 3점이 유난했나). 오늘과 닮은 날만 근거로 쓴다")
            for d in same[-12:]: print("     " + ctx(d))
        four = [d for d in X if len(five(d) & set(N)) == 4]
        if not same and four: print(f"   넷이 같은 경기 {len(four)}번 {F.wl(four, t)}: " + ", ".join(f"{d['date'][5:]} {F.opp(d, t)} {F.mg(d, t):+d}({'·'.join(ko.get(n, n) for n in five(d) - set(N))} 대신 {'·'.join(ko[n] for n in set(N) - five(d))})" for d in four[-5:]))
        from collections import Counter
        C = Counter(frozenset(five(d)) for d in X[-15:]).most_common(1)[0]
        if C[0] != frozenset(N): print(f"   평소 다섯의 36분당 합: {tot(C[0])} → 무엇을 얻고 무엇을 잃었나")
        gone = [n for n in C[0] if n not in N]
        if gone:   # 선발 다섯의 합은 짐작일 뿐이다. 벤치가 채우므로 팀 전체 숫자로 확인한다
            Wn = [d for d in X if not (set(gone) & {p["n"] for p in d["ps"][t] if p.get("starter")})]; Wy = [d for d in X if set(gone) <= {p["n"] for p in d["ps"][t] if p.get("starter")}]
            z5 = lambda L: "0경기" if not L else f"{len(L)}경기 공리 {sum(d['ts'][t]['oreb'] for d in L)/len(L):.1f} 3점 {sum(d['ts'][t]['tpm'] for d in L)/len(L):.1f}/{sum(d['ts'][t]['tpa'] for d in L)/len(L):.1f} 골밑 {sum(d['ts'][t]['paint'] for d in L)/len(L):.0f} 공격횟수 {sum(d['ts'][t]['poss'] for d in L)/len(L):.0f} | 상대 공리 {sum(d['ts'][F.opp(d, t)]['oreb'] for d in L)/len(L):.1f} 3점시도 {sum(d['ts'][F.opp(d, t)]['tpa'] for d in L)/len(L):.1f} 골밑 {sum(d['ts'][F.opp(d, t)]['paint'] for d in L)/len(L):.0f}"
            print(f"   실제로도 그렇게 바뀌었나(팀 전체): {'·'.join(ko.get(n, n) for n in gone)} 선발 아닌 {z5(Wn)}")
            print(f"                                     선발인 {z5(Wy)}  ← 여기서 안 바뀌었으면 선발 다섯의 합만 보고 '라인업 성격이 바뀌었다'고 쓰지 않는다")
        print(f"   최근 15경기에서 가장 자주 나온 선발({C[1]}번): {', '.join(ko.get(n, n) + ('(오늘 결장)' if ko.get(n, n) in outs else '') for n in C[0])}")
def fights(g, A, F, lu=None):
    """[22 싸움별 비교] 다섯 자리를 리바운드·골밑·외곽 싸움으로 합쳐 본다(지침 원문 16)."""
    print("\n=== [22 싸움별 비교] 자리 하나로 끝내지 않는다. '3번은 높이에서 앞서지만 5번에서 밀려 리바운드는 저쪽' 처럼 여러 자리를 합쳐 싸움마다 결론을 낸다. 림어택·포스트업을 막을 4·5번이 상대에게 있나, 외곽에서 누가 밀리나. 리바운드·골밑·외곽은 예시이고 이 매치의 싸움을 스스로 찾는다. 그 싸움에서 이긴 날 실제로 승패·점수 차·총점이 달라졌는지 확인하고, 강하면 픽의 근거로 쓴다(원문 17). eye.fights 에 적는다")
    print("  공격 리바운드는 핸디의 단독 근거가 못 된다(원문 18): 우위가 큰 팀 53/107, 실제 4개 이상 더 잡은 팀 120/239, 8개 이상 40/84. 슛에서도 앞설 이유가 있을 때만 덧붙인다")
    P = {}
    for s in "ha":
        t, X = g[s]["k"], A[g[s]["k"]]; ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}; en = {v: n for n, v in ko.items()}; H = heights(t)
        for k_, v_ in json.load(open(f"{ROOT}/model/names_ko.json")).items():
            if isinstance(v_, str) and any(p["n"] == k_ for d in X[-10:] for p in d["ps"][t]): en.setdefault(v_, k_)
        P[s] = []
        for q in (lu or {}).get(s) or []:
            n = en.get(q.split("(")[0]); V = [p for d in X for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0]
            if not V: P[s].append(None); continue
            c = lambda k, W=V: sum((p.get(k) or 0) for p in W); m = c("min")
            P[s].append(dict(n=q.split("(")[0], out="(" in q, h=H.get(n) or 0, m=m / len(V), reb=36*c("reb")/m, oreb=36*c("oreb")/m, two=36*(c("fga")-c("tpa"))/m, twop=100*(c("fgm")-c("tpm"))/max(1, c("fga")-c("tpa")), fta=36*c("fta")/m, blk=36*c("blk")/m, stl=36*c("stl")/m, pf=36*c("pf")/m, tpa=36*c("tpa")/m, tpp=100*c("tpm")/max(1, c("tpa")), l5=f"{c('tpm', V[-5:])}/{c('tpa', V[-5:])}"))
    if any(len(P[s]) != 5 or None in P[s] for s in "ha"): print("  선발 다섯을 eye.lineup 에 적은 뒤 다시 돌린다"); return
    for z in range(5):
        a, b = P["h"][z], P["a"][z]
        print(f"  {z+1}번 {a['n']}{'(결장)' if a['out'] else ''} {a['h']}cm {a['m']:.0f}분 vs {b['n']}{'(결장)' if b['out'] else ''} {b['h']}cm {b['m']:.0f}분 | 키 {a['h']-b['h']:+d}cm" if a['h'] and b['h'] else f"  {z+1}번 {a['n']} vs {b['n']}")
        print(f"     리바 {a['reb']:.1f}(공리 {a['oreb']:.1f}) : {b['reb']:.1f}({b['oreb']:.1f}) | 안쪽 공격 2점시도 {a['two']:.1f}({a['twop']:.0f}%) 자유투 {a['fta']:.1f} : {b['two']:.1f}({b['twop']:.0f}%) {b['fta']:.1f} | 막는 힘 블록 {a['blk']:.1f} 반칙 {a['pf']:.1f} : {b['blk']:.1f} {b['pf']:.1f} | 바깥 3점 {a['tpa']:.1f}개({a['tpp']:.0f}%, 최근5 {a['l5']}) : {b['tpa']:.1f}개({b['tpp']:.0f}%, 최근5 {b['l5']})")
    Z = {t: F.st(A[t], t) for t in A}; low = {"공리허용", "페인트실점", "상대삼점비중", "상대삼점"}
    rk = lambda t, k: 1 + sum((Z[x][k] < Z[t][k]) if k in low else (Z[x][k] > Z[t][k]) for x in Z)
    for u, w in (("h", "a"), ("a", "h")):
        t, o = g[u]["k"], g[w]["k"]; big = [x for x in P[w][3:]]
        print(f"  {g[u]['n']} 공격 대 {g[w]['n']} 수비(팀 시즌 순위): 공격 리바운드 {rk(t,'공리')}위 대 막기 {rk(o,'공리허용')}위 | 골밑 득점 {rk(t,'페인트')}위 대 골밑 실점 {rk(o,'페인트실점')}위(적을수록 1위) | 3점 비중 {rk(t,'삼점비중')}위·성공 {rk(t,'삼점')}위 대 시도 억제 {rk(o,'상대삼점비중')}위")
        for lab, fn in (("공격 리바운드 4개 이상 앞선", lambda d: d["ts"][t]["oreb"] - d["ts"][F.opp(d, t)]["oreb"] >= 4), ("공격 리바운드 4개 이상 밀린", lambda d: d["ts"][F.opp(d, t)]["oreb"] - d["ts"][t]["oreb"] >= 4), ("골밑 10점 이상 앞선", lambda d: d["ts"][t]["paint"] - d["ts"][F.opp(d, t)]["paint"] >= 10), ("골밑 10점 이상 밀린", lambda d: d["ts"][F.opp(d, t)]["paint"] - d["ts"][t]["paint"] >= 10), ("3점 4개 이상 앞선", lambda d: d["ts"][t]["tpm"] - d["ts"][F.opp(d, t)]["tpm"] >= 4), ("실책 4개 이상 적은", lambda d: d["ts"][F.opp(d, t)]["tov"] - d["ts"][t]["tov"] >= 4)):
            L = [d for d in A[t] if fn(d)]
            if L: print(f"     이 싸움에서 {lab} 날 {F.wl(L, t)} (시즌 {F.wl(A[t], t)}) 합계 {sum(sum(d['score'].values()) for d in L)/len(L):.0f}")
        print(f"     안쪽을 가장 많이 파는 선수: " + ", ".join(f"{x['n']}({x['two']:.0f}번 {x['twop']:.0f}%, 자유투 {x['fta']:.1f})" for x in sorted(P[u], key=lambda x: -x['two'])[:2]) + " ← 막을 4·5번: " + ", ".join(f"{x['n']} {x['h']}cm 블록 {x['blk']:.1f} {x['m']:.0f}분" for x in big))
def cover_side(g, A, F):
    """[23 마핸이냐 플핸이냐] 주는 팀이 그만큼 벌릴 팀인지, 받는 팀이 버틸 팀인지 양쪽을 같은 자리에 놓고 본다(지침 원문 19)."""
    hv = g["m"]["lines"].get("hv")
    if hv is None or hv == 0: return
    gv, tk = ("h", "a") if hv < 0 else ("a", "h"); L0 = abs(hv); net = {t: sum(F.mg(d, t) for d in A[t]) / len(A[t]) for t in A}
    adj = {t: net[t] + sum(net[F.opp(d, t)] for d in A[t]) / len(A[t]) for t in A}; rk = lambda t: 1 + sum(adj[x] > adj[t] for x in adj)
    print(f"\n=== [23 마핸이냐 플핸이냐] {g[gv]['n']} -{L0:g} / {g[tk]['n']} +{L0:g}. 결장 하나로 정하지 않는다. 핸디 크기로 선을 긋지도 않는다. 마핸이 될 이유와 안 될 이유, 플핸이 버틸 이유와 무너질 이유를 다 꺼내 놓고 더 가능성 높은 쪽을 고른다. **아래 횟수로 픽을 정하지 않는다**: 매치업·흐름·일정으로 먼저 고르고, 이 기록은 같은 쪽이면 확신을 높이고 반대면 다시 저울질하거나 약하게 본다(원문 20). eye.side 에 적는다")
    for z, want in ((gv, "이 팀이 그만큼 벌리는 팀인가"), (tk, "이 팀이 그 안에서 버티는 팀인가")):
        t, X = g[z]["k"], A[g[z]["k"]]; me = z == gv; hm = z == "h"
        ok = (lambda d: F.mg(d, t) > L0) if me else (lambda d: F.mg(d, t) > -L0); c = lambda W: f"{sum(map(ok, W))}/{len(W)}"
        en = {v[0]: n for n, v in (g[z].get("roster") or {}).items()}; off = [en[x["n"]] for x in g[z]["inj"] if x["st"] == "결장" and x["n"] in en and (x.get("pts") or 0) >= 10]
        o_ = g[tk if me else gv]["k"]; near = sorted(X, key=lambda d: abs(adj[F.opp(d, t)] - adj[o_]))[:10]; ho = [d for d in X if (d["home"] == t) == hm]
        print(f"-- {g[z]['n']}: {want} | 시즌 {F.wl(X, t)}, 상대 세기까지 보정한 전력 {adj[t]:+.1f}({rk(t)}위) | 최근5 {F.wl(X[-5:], t)}, 최근10 {F.wl(X[-10:], t)}")
        print(f"   오늘 핸디만큼 {'벌린' if me else '버틴'} 경기: 시즌 {c(X)}, 최근10 {c(X[-10:])}, 최근5 {c(X[-5:])}, {'홈' if hm else '원정'} {c(ho)}, 오늘 상대와 세기가 비슷한 10팀 상대 {c(near)}")
        for n in off:
            W = [d for d in X if n not in F.played(d, t)]
            if W and len(W) < len(X): print(f"   {g[z]['n']} {next(k for k, v in en.items() if v == n)} 없던 {len(W)}경기 {F.wl(W, t)}, {'벌린' if me else '버틴'} {c(W)}: " + ", ".join(f"{d['date'][5:]} {'홈' if d['home'] == t else '원정'} {F.opp(d, t)}({adj[F.opp(d, t)]:+.0f}) {F.mg(d, t):+d}" for d in W[-9:]))
        P = [(d, F.cover(d, t)) for d in X if F.cover(d, t) and ((F.cover(d, t)[0] < 0) == me) and abs(abs(F.cover(d, t)[0]) - L0) <= 3]
        if P: print(f"   비슷한 숫자를 {'줬을' if me else '받았을'} 때 {sum(k[1] > 0 for _, k in P)}/{len(P)}: " + ", ".join(f"{d['date'][5:]} {F.opp(d, t)} {k[0]:+g} → {F.mg(d, t):+d}" for d, k in P[-8:]))
    e = adj[g[gv]["k"]] - adj[g[tk]["k"]] + (2.0 if gv == "h" else -2.0)
    print(f"   전력 차만 보면(결장·일정 빼고, 홈 2점) {g[gv]['n']} {e:+.1f}점. 라인 {L0:g}과의 차이는 시장이 결장·일정으로 얹은 몫이다. 그 몫이 맞는지 따진다")
SB = {"GSW": "GS", "NOP": "NO", "NYK": "NY", "SAS": "SA", "UTA": "UTAH", "WAS": "WSH"}
def _get(u):
    for _ in range(2):
        try: return json.load(urllib.request.urlopen(u, timeout=20))
        except Exception: pass
def h2h(g, A, F):
    """[24 맞대결 상성] 이번 시즌과 지난 시즌(플레이오프 포함) 맞대결. 지금도 있는 선수가 그 상대로 어땠는지를 본다(지침 원문 21)."""
    h, a = g["h"]["k"], g["a"]["k"]; print(f"\n=== [24 맞대결 상성] {g['a']['n']} @ {g['h']['n']}. 승패 횟수가 아니라 지금도 뛰는 선수끼리 어땠는지를 본다. 멤버가 많이 바뀌었으면 참고만 한다. **과하게 보지 않는다**: 픽을 먼저 고르고, 같은 방향이면 확신을 더하는 용도다. eye.h2h 에 적는다")
    for t, w in ((h, 1), (a, 0)):
        L = [F.mg(d, t) for d in A[t] if (d["home"] == t) == bool(w)]
        if L: print(f"  오늘 {'홈' if w else '원정'} {t}: 이번 시즌 {'홈' if w else '원정'} {sum(x > 0 for x in L)}승 {sum(x < 0 for x in L)}패 평균 {sum(L)/len(L):+.1f}, 최근 5경기 {L[-5:]}")
    ko = {t: {n: v[0] for n, v in (g[s].get("roster") or {}).items()} for s, t in (("h", h), ("a", a))}; off = {x["n"] for s in "ha" for x in g[s]["inj"] if x["st"] == "결장"}
    G = []
    for d in A[h]:
        if a in d["teams"]:
            G.append(dict(d=d["date"], s="이번", home=d["home"], sc=d["score"], sp=((d.get("lines") or {}).get("close") or {}).get("spread"), P={t: [(p["n"], p["min"], p["pts"], p["fgm"], p["fga"]) for p in d["ps"][t] if p["played"] and p["min"] > 0] for t in (h, a)}))
    try: R = [r for r in json.load(open(f"{ROOT}/model/backfill/prev_games.json"))["rows"] if {r[1], r[2]} == {h, a}]
    except Exception: R = []
    for r in R:
        x = _get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={r[0].replace('-', '')}") or {}
        e = next((e for e in x.get("events", []) if {t["team"]["abbreviation"] for t in e["competitions"][0]["competitors"]} == {SB.get(h, h), SB.get(a, a)}), None)
        q = _get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={e['id']}") if e else None; P = {h: [], a: []}
        for t in ((q or {}).get("boxscore") or {}).get("players") or []:
            k = h if t["team"]["abbreviation"] == SB.get(h, h) else a; st = t["statistics"][0]; ix = {n: st["labels"].index(n) for n in ("MIN", "PTS", "FG")}
            for y in st["athletes"]:
                v = y.get("stats") or []
                if v and str(v[ix["MIN"]]).isdigit() and int(v[ix["MIN"]]) > 0: m_, n_ = v[ix["FG"]].split("-"); P[k].append((y["athlete"]["displayName"], int(v[ix["MIN"]]), int(v[ix["PTS"]]), int(m_), int(n_)))
        G.append(dict(d=r[0], s="지난 플옵" if e and e["season"]["type"] == 3 else "지난", home=r[1], sc={r[1]: r[3], r[2]: r[4]}, sp=r[5], P=P))
    if not G: print("  두 시즌 안에 맞대결 없음"); return
    for z in sorted(G, key=lambda z: z["d"]):
        m = z["sc"][h] - z["sc"][a]; sp = None if z["sp"] is None else (z["sp"] if z["home"] == h else -z["sp"])
        gone = {t: [f"{n.split()[-1]} {p}" for n, mi, p, _, _ in sorted(z["P"][t], key=lambda p: -p[2]) if mi >= 18 and (n not in ko[t] or ko[t][n] in off)][:5] for t in (h, a)}
        print(f"  {z['s']} {z['d']} {'홈' if z['home'] == h else '원정'}({g['h']['n']} 기준) {z['sc'][h]}-{z['sc'][a]} ({m:+d}) 합계 {sum(z['sc'].values())}" + (f" 그날 라인 {sp:+g}" if sp is not None else "") + "".join(f" | {t} 오늘 없는 주축 {v}" for t, v in gone.items() if v))
    for s, t in (("h", h), ("a", a)):
        T = {}
        for z in G:
            for n, mi, p, m_, n_ in z["P"][t]:
                if n in ko[t] and mi >= 15: T.setdefault(n, []).append((mi, p, m_, n_, z["s"]))
        for n, v in sorted(T.items(), key=lambda x: -sum(y[1] for y in x[1]) / len(x[1]))[:7]:
            c = [p["pts"] for d in A[t] for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0]; po = [y for y in v if "플옵" in y[4]]
            f = lambda q: f"{sum(y[1] for y in q)/len(q):.1f}점 야투 {sum(y[2] for y in q)}/{sum(y[3] for y in q)}({100*sum(y[2] for y in q)/max(1, sum(y[3] for y in q)):.0f}%)"
            print(f"   {ko[t][n]}{'(결장)' if ko[t][n] in off else ''}: 맞대결 {len(v)}경기 {f(v)}" + (f" [정규 {f([y for y in v if y not in po])} / 플옵 {len(po)}경기 {f(po)}]" if po and len(po) < len(v) else "") + (f" | 이번 시즌 평균 {sum(c)/len(c):.1f}점" if c else ""))
def notes(g, A, F):
    """[25 흥미로운 기록] 오늘과 같은 상황에서 두 팀이 각각 어땠나. 승리와 핸디를 같이, 양쪽을 한 쌍으로 본다(지침 원문 22)."""
    print("\n=== [25 흥미로운 기록] 오늘 상황과 바로 이어지는 것만 1~3개 고른다. 이겼다는 것만 쓰지 말고 핸디는 몇 번 됐는지, 상대 팀은 그 상황에서 어땠는지를 같이 쓴다. 글에는 내 픽에 힘이 되는 것만 쓰고, 반대 기록은 저울질에 올려 eye.counter 에 적는다. eye.notes 에 적는다")
    D8 = dt.date.fromisoformat; day = max(d["date"] for X in A.values() for d in X); T0 = g.get("date") or None
    S = {"이번": [], "지난": []}
    for d in {d["id"]: d for X in A.values() for d in X}.values(): S["이번"].append((d["date"], d["home"], next(t for t in d["teams"] if t != d["home"]), d["score"], ((d.get("lines") or {}).get("close") or {}).get("spread"), d))
    try: S["지난"] = [(r[0], r[1], r[2], {r[1]: r[3], r[2]: r[4]}, r[5], None) for r in json.load(open(f"{ROOT}/model/backfill/prev_games.json"))["rows"] if r[0] < "2026-04-14"]
    except Exception: pass
    Z = {}
    for s, L in S.items():
        last = {}; Z[s] = []
        for x in sorted(L, key=lambda x: x[0]):
            r = [(D8(x[0]) - D8(last[t])).days - 1 if t in last else None for t in (x[1], x[2])]; last[x[1]] = last[x[2]] = x[0]; Z[s].append(x + (r[0], r[1]))
    def out(nm, t, f):
        for s in ("이번", "지난"):
            L = [z for z in Z[s] if t in z[1:3] and f(z)]; 
            if not L: continue
            m = [z[3][t] * 2 - sum(z[3].values()) for z in L]; c = [m_ + (z[4] if z[1] == t else -z[4]) for m_, z in zip(m, L) if z[4] is not None]
            print(f"  {nm} [{s} 시즌] {len(L)}경기 {sum(x > 0 for x in m)}승 {sum(x < 0 for x in m)}패 평균 {sum(m)/len(m):+.1f} | 핸디 {sum(x > 0 for x in c)}번 성공 {sum(x < 0 for x in c)}번 실패" + (f" 적특 {c.count(0)}" if 0 in c else "") + (" | " + ", ".join(f"{z[0][5:]} {z[2] if z[1] == t else z[1]} {m_:+d}({(z[4] if z[1] == t else -z[4]):+g})" if z[4] is not None else f"{z[0][5:]} {m_:+d}" for m_, z in zip(m, L)) if len(L) <= 14 else ""))
    h, a = g["h"]["k"], g["a"]["k"]; hn, an = g["h"]["n"], g["a"]["n"]
    now = D8(os.environ.get("MSD") or next((x for x in __import__("sys").argv[1:] if x[:2] == "20"), day)); rest = {t: (now - D8(max(d["date"] for d in A[t]))).days - 1 for t in (h, a)}
    B = lambda r: "백투백" if r == 0 else "하루 휴식" if r == 1 else "이틀 이상 휴식"; same = lambda r, q: r is not None and B(r) == B(q)
    print(f" 오늘: {hn} 홈 {B(rest[h])} / {an} 원정 {B(rest[a])}")
    out(f"{hn} 홈 {B(rest[h])}", h, lambda z: z[1] == h and same(z[6], rest[h]))
    if B(rest[h]) != B(rest[a]): out(f"{hn} 홈 {B(rest[h])}, 상대 원정 {B(rest[a])}", h, lambda z: z[1] == h and same(z[6], rest[h]) and same(z[7], rest[a]))
    out(f"{an} 원정 {B(rest[a])}", a, lambda z: z[2] == a and same(z[7], rest[a]))
    for t, n in ((h, hn), (a, an)):
        X = A[t]; m = [F.mg(d, t) for d in X]; cl = [x for x in m if abs(x) <= 5]; k = 0
        for x in reversed(m):
            if (x > 0) == (m[-1] > 0): k += 1
            else: break
        print(f"  {n}: 5점 차 이내 {sum(x > 0 for x in cl)}승 {sum(x < 0 for x in cl)}패 | 지금 {k}연{'승' if m[-1] > 0 else '패'}")
    for s, t, hm in (("h", h, True), ("a", a, False)):
        en = {v[0]: n for n, v in (g[s].get("roster") or {}).items()}
        for x in g[s]["inj"]:
            n = en.get(x["n"])
            if x["st"] != "결장" or not n or (x.get("pts") or 0) < 15: continue
            ids = {d["id"] for d in A[t] if not any(p["n"] == n and p["played"] and p["min"] > 0 for p in d["ps"][t])}
            out(f"{g[s]['n']} {x['n']} 없는 {'홈' if hm else '원정'}", t, lambda z: z[5] and z[5]["id"] in ids and (z[1] == t) == hm)
OK_ = {"전력": .70, "새 결장": .12, "오래된 결장": .12, "최근 흐름": .19, "백투백": 1.9, "2점·골밑": 1.0, "공격 리바운드": 6.6}   # 두 시즌 2,152경기에서 잰 크기(12/29)
def order_calc(g, A, day):
    """승패 요소를 점수 차에 준 영향 크기로 잰다(홈팀 기준 +). 시즌 전력은 상대 수준을 반영한다."""
    h, a = g["h"]["k"], g["a"]["k"]; D8 = dt.date.fromisoformat; op = lambda d, t: next(x for x in d["teams"] if x != t); mg = lambda d, t: 2 * d["score"][t] - sum(d["score"].values()); av = lambda L: sum(L) / len(L) if L else 0
    raw = lambda d, t: mg(d, t) - (2.5 if d["home"] == t else -2.5); srs = {t: av([raw(d, t) for d in X]) for t, X in A.items()}; adj = lambda t, L: av([raw(d, t) + srs[op(d, t)] for d in L])
    def absn(s, t):
        L = A[t]; new = old = 0; en = {v[0]: n for n, v in (g[s].get("roster") or {}).items()}; o = {en.get(x["n"]) for x in g[s]["inj"] if x["st"] == "결장"} - {None}
        for n in o:
            v = [(i, p["min"], p["pts"]) for i, d in enumerate(L) for p in d["ps"][t] if p["n"] == n and p["played"] and p["min"] > 0]
            if len(v) < 5 or v[-1][0] < len(L) - 25 or av([z[1] for z in v]) < 20: continue
            if len(L) - 1 - v[-1][0] <= 2: new += av([z[2] for z in v])
            else: old += av([z[2] for z in v]) * min(1, len(v) / len(L))
        return new, old
    (nh, oh), (na, oa) = absn("h", h), absn("a", a); b = {t: (D8(day) - D8(A[t][-1]["date"])).days == 1 for t in (h, a)}; po = lambda d: sum(d["ts"][t]["fga"] + .44 * d["ts"][t]["fta"] - d["ts"][t]["oreb"] + d["ts"][t]["tov"] for t in d["teams"]) / 2
    p2 = lambda d, t: (d["ts"][t]["fgm"] - d["ts"][t]["tpm"]) / max(1, d["ts"][t]["fga"] - d["ts"][t]["tpa"]); pt = lambda d, t: 100 * (d["ts"][t].get("paint") or 0) / po(d); ob = lambda d, t: d["ts"][t]["oreb"] / max(1, d["ts"][t]["oreb"] + d["ts"][op(d, t)]["dreb"])
    ex = lambda f, t, u: av([f(d, t) for d in A[t]]) + av([f(d, op(d, u)) for d in A[u]]); df = lambda f: ex(f, h, a) - ex(f, a, h)
    V = {"전력": adj(h, A[h]) - adj(a, A[a]), "새 결장": na - nh, "오래된 결장": oa - oh, "최근 흐름": (adj(h, A[h][-10:]) - adj(h, A[h])) - (adj(a, A[a][-10:]) - adj(a, A[a])), "백투백": b[a] - b[h], "2점·골밑": 17.5 * df(p2) + .054 * df(pt), "공격 리바운드": df(ob)}
    return {k: round(v * OK_[k], 1) for k, v in V.items()}
def order(g, A, F, day):
    """[26 영향이 큰 순서] 지침 원문 24. 지금 분석 위에 덧대는 저울이다."""
    V = order_calc(g, A, day); h, a = g["h"], g["a"]
    print("\n=== [26 영향이 큰 순서] 승패 요소를 점수 차에 준 영향 크기로 늘어놓은 것. 지금까지의 분석을 대신하지 않는다. 큰 것부터 쓰고, 부딪히면 큰 쪽을 더 크게 본다. 맞대결 전적·접전 기록·홈원정 강세는 영향이 거의 0이라 위 요소를 뒤집지 못한다. 이 숫자를 더해 핸디나 언오버를 고르지 않는다(시험에서 52%). eye.order 에 적는다")
    for k, v in sorted(V.items(), key=lambda x: -abs(x[1])): print(f"  {k}: {h['n'] if v > 0 else a['n'] if v < 0 else '같음'} 쪽 {abs(v):.1f}점")
    un = [x["n"] for s in "ha" for x in g[s]["inj"] if "불투명" in x["st"] and (x.get("pts") or 0) >= 8]
    if un: print(f"  출전 불투명({', '.join(un)})은 넣지 않은 값이다. 쉰다고 보면 평균 득점 10점마다 1.2점쯤 상대 쪽으로 더 기운다")
    L = lambda t, i: sum(d["ts"][t if i < 2 else F.opp(d, t)][("tpa", "tpm")[i % 2]] for d in A[t]) / len(A[t]); lg = [sum(L(t, i) for t in A) / len(A) for i in range(2)]; rk = lambda t, i: 1 + sum(L(x, i) > L(t, i) for x in A)
    print("  3점은 개수로 본다(매치업에서 3개 넘게 앞서면 71%가 실제로 더 넣었다). 그날 성공률이 터진다·식는다는 근거로 쓰지 않는다. 개수에서 앞서도 핸디는 49%였다")
    for t, u in ((h, a), (a, h)): print(f"   {t['n']}: 시도 {L(t['k'], 0):.0f}개(많은 순 {rk(t['k'], 0)}위), 상대 {u['n']}은 {L(u['k'], 2):.0f}개를 내줌(많이 내주는 순 {rk(u['k'], 2)}위) → 예상 시도 {L(t['k'], 0) + L(u['k'], 2) - lg[0]:.0f}개, 성공 {L(t['k'], 1) + L(u['k'], 3) - lg[1]:.1f}개")
def stretch(g, A, F):
    """[27 핸디 직전 확인] 이기는 힘이 점수 차도 벌리나, 결장 팀의 남은 선수와 벤치는 누구인가(지침 29일 복기)."""
    av = lambda L: sum(L) / len(L) if L else 0
    print("\n=== [27 핸디 직전 확인] ① [일반승]의 첫 이유가 뜻대로 되면 오늘 핸디를 넘길 만큼 벌어지나. 벌어진다고 보이면 반대쪽 플핸을 고르지 않는다(eye.stretch) ② 상대 결장을 보고 마핸을 고르기 전에 남은 선수의 매치업([18]·[24])과 아래 벤치부터 본다(eye.left)\n  ※ 이 답이 핸디 픽을 정한다. 픽보다 먼저 답한다: 벌린다 → 마핸, 결장 팀이 버틴다 → 플핸, 반반은 상대가 무엇으로 막는지 댈 때만. 약한 픽은 반대편에서 처음부터 다시 분석해 이유가 더 큰 쪽으로 낸다(eye.again)")
    for s in "ha":
        t = g[s]["k"]; X = A[t]; ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}; off = {y["n"] for y in g[s]["inj"] if y["st"] == "결장"}; W = [d for d in X if F.mg(d, t) > 0]
        print(f"  {g[s]['n']}: 벤치 득점 시즌 {av([d['ts'][t].get('bench') or 0 for d in X]):.0f}점, 최근5 {[d['ts'][t].get('bench') for d in X[-5:]]} (상대 벤치 시즌 {av([d['ts'][F.opp(d, t)].get('bench') or 0 for d in X]):.0f}점)")
        for nm, f in (("상대보다 실책 4개 이상 적은", lambda d: d["ts"][F.opp(d, t)]["tov"] - d["ts"][t]["tov"] >= 4), ("3점 4개 이상 더 넣은", lambda d: d["ts"][t]["tpm"] - d["ts"][F.opp(d, t)]["tpm"] >= 4), ("골밑 10점 이상 앞선", lambda d: (d["ts"][t].get("paint") or 0) - (d["ts"][F.opp(d, t)].get("paint") or 0) >= 10), ("벤치 10점 이상 앞선", lambda d: (d["ts"][t].get("bench") or 0) - (d["ts"][F.opp(d, t)].get("bench") or 0) >= 10)):
            q = [F.mg(d, t) for d in X if f(d)]
            if q: print(f"     {nm} 날 {len(q)}경기: {sum(x > 0 for x in q)}승 {sum(x < 0 for x in q)}패 평균 {av(q):+.1f}, 10점 차 이상 승 {sum(x >= 10 for x in q)}번")
        B = {}
        for d in X:
            for p in d["ps"][t]:
                if p["played"] and p["min"] > 0 and not p.get("starter"): B.setdefault(p["n"], []).append((d["date"], p["min"], p["pts"]))
        last = {d["date"] for d in X[-5:]}; L = []
        for n, v in B.items():
            r = [y for y in v if y[0] in last]
            if n in ko and ko[n] not in off and len(r) >= 2: L.append((av([y[2] for y in r]), n, r, v))
        for a5, n, r, v in sorted(L, key=lambda z: -z[0])[:5]: print(f"     벤치 {ko[n]}: 최근5 중 {len(r)}경기 {av([y[1] for y in r]):.0f}분 {a5:.1f}점 {[y[2] for y in r]} | 벤치로 나온 시즌 {len(v)}경기 {av([y[2] for y in v]):.1f}점, 최고 {max(y[2] for y in v)}점")
def style(g, A, F):
    """[0 팀의 농구] 두 팀이 어떤 농구를 하려는 팀이고, 만나면 누구 뜻대로 흘러가나(지침 원문 26). 시즌·최근10·지금 멤버를 늘 나란히 놓는다."""
    import collections
    def prof(L, t, o=False):
        a = collections.Counter()
        for d in L:
            for k, v in d["ts"][F.opp(d, t) if o else t].items(): a[k] += v or 0
        p = a["poss"] or 1; fga = a["fga"] or 1
        return {"3점 득점": 300*a["tpm"]/p, "3점 시도 비중": 100*a["tpa"]/fga, "골밑 득점": 100*a["paint"]/p, "자유투 득점": 100*a["ftm"]/p, "속공 득점": 100*a["fb"]/p, "3점 성공률": 100*a["tpm"]/(a["tpa"] or 1), "속도": p/max(1, len(L))}
    RK = {}
    def rank(o, w, k, t):
        if (o, w) not in RK: RK[o, w] = {x: prof(A[x][-w:] if w else A[x], x, o) for x in A}
        Q = RK[o, w]; return Q[t][k], sorted(Q, key=lambda x: -Q[x][k]).index(t) + 1
    print("\n=== [0 팀의 농구] 맨 먼저 읽는다: ① 두 팀은 각각 어떤 농구를 하려는 팀인가 ② 상대가 그걸 하게 놔두나 ③ 누구 뜻대로 흘러가나. 여기서 픽을 정하지 않는다. 그림을 세우고 [1]~[27]로 확인한다")
    print("  순위는 모두 '많은 순'이다. 상대가 많이 내주면(1위 쪽) 그 농구가 통하는 자리, 적게 내주면(30위 쪽) 막히는 자리다. 시즌과 최근10이 다르면 둘 다 쓴다. 한쪽 숫자만 골라 쓰지 않는다")
    for s, o in (("h", "a"), ("a", "h")):
        t, u = g[s]["k"], g[o]["k"]; ko = {n: v[0] for n, v in (g[s].get("roster") or {}).items()}; inv = {v: k for k, v in ko.items()}
        out = [inv.get(y["n"], y["n"]) for y in g[s]["inj"] if y["st"] == "결장" and (y.get("min") or 0) >= 20 and "출전 유력" not in (y.get("flag") or "")]; N = [d for d in A[t] if not any(n in F.played(d, t) for n in out)]
        print(f"  ■ {g[s]['n']} (지금 멤버 = {', '.join(ko.get(n, n) for n in out) or '결장 없음'} 없이 치른 {len(N)}경기)")
        v, r = rank(False, 0, "속도", t); v2, r2 = rank(False, 10, "속도", t); print(f"     속도 시즌 {v:.0f}({r}위) 최근10 {v2:.0f}({r2}위)" + (f" 지금 멤버 {prof(N, t)['속도']:.0f}" if N else ""))
        rows = []
        for k in ("3점 시도 비중", "3점 득점", "골밑 득점", "자유투 득점", "속공 득점"):
            a, b = rank(False, 0, k, t), rank(False, 10, k, t); c, e = rank(True, 0, k, u), rank(True, 10, k, u); rows.append((a[1], k, a, b, c, e))
        for _, k, a, b, c, e in sorted(rows):
            tag = "하려는 것" if a[1] <= 8 or b[1] <= 8 else "안 하는 것" if a[1] >= 23 and b[1] >= 23 else "보통"
            say = lambda q: "많이 내줌" if q[1] <= 10 else "잘 막음" if q[1] >= 21 else "보통"
            print(f"     [{tag}] {k}: 시즌 {a[0]:.0f}({a[1]}위) 최근10 {b[0]:.0f}({b[1]}위)" + (f" 지금 {prof(N, t)[k]:.0f}" if N else "") + f" ↔ 상대가 내주는 것 시즌 {c[0]:.0f}({c[1]}위 {say(c)}) 최근10 {e[0]:.0f}({e[1]}위 {say(e)})" + (" ※ 시즌과 최근이 다르다" if say(c) != say(e) else ""))
