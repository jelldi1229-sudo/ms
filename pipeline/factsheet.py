"""총평 점검용 사실표: python3 pipeline/factsheet.py YYYY-MM-DD [경기id ...]
글의 근거를 대조하는 용도. 사이트에는 쓰지 않는다. 각 팀의 휴식·이동, 오늘 결장자를 뺀 '지금 라인업' 경기, 맞대결 당시 결장을 뽑는다."""
import json, glob, math, os, sys, datetime as dt
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = sys.argv[1]; only = set(sys.argv[2:])
S = json.load(open(f"{ROOT}/site/data/{D}.json")); AT = json.load(open(f"{ROOT}/model/arena.json"))["at"]
G = sorted((d for d in (json.load(open(f)) for f in glob.glob(f"{ROOT}/model/backfill/docs/*.json")) if d.get("status") == "closed" and "2026-10-20" <= d["date"] < D), key=lambda d: d["date"])
day = dt.date.fromisoformat
def km(a, b):
    p, q, r, s = map(math.radians, (*AT[a], *AT[b]))
    return round(12742 * math.asin(math.sqrt(math.sin((r-p)/2)**2 + math.cos(p)*math.cos(r)*math.sin((s-q)/2)**2)))
def avg(l): return round(sum(l)/len(l), 1) if l else None
def wl(l): return f"{sum(x > 0 for x in l)}승 {sum(x < 0 for x in l)}패 득실 {avg(l)}"
def record(t, d):
    w = [x["score"][t]*2 > sum(x["score"].values()) for x in G if t in x["teams"] and x["date"] < d]; return f"{sum(w)}-{len(w)-sum(w)}"
def games(t):
    out, pr = [], None
    for d in G:
        if t not in d["teams"]: continue
        o = [x for x in d["teams"] if x != t][0]; h = d["home"] == t
        rest = (day(d["date"]) - day(pr["date"])).days - 1 if pr else None
        sp = ((d.get("lines") or {}).get("close") or {})
        s = sp.get("spread"); s = None if s is None else (s if h else -s)
        od = [x for x in G if o in x["teams"] and x["date"] < d["date"]]
        orest = (day(d["date"]) - day(od[-1]["date"])).days - 1 if od else None
        out.append(dict(d=d["date"], o=o, h=h, m=d["score"][t]-d["score"][o], tot=sum(d["score"].values()), rest=rest, orest=orest, sp=s, tv=sp.get("total"),
                        on={p["n"] for p in d["ps"][t] if p["played"] and p["min"] > 0}, oon={p["n"] for p in d["ps"][o] if p["played"] and p["min"] > 0}))
        pr = d
    return out
def line(x, outs, kor):
    miss = [kor[n] for n in outs if n not in x["on"]]
    c = "" if x["sp"] is None else f" 라인{x['sp']:+}{'O' if x['m']+x['sp']>0 else 'X'}"
    return f"{x['d'][5:]} {'홈' if x['h'] else '원정'} {x['o']}({record(x['o'], x['d'])}) {x['m']:+} 합{x['tot']}{c} 휴식{x['rest']}/상대{x['orest']}" + (f" 결장[{','.join(miss)}]" if miss else "")
for g in S["nba"]:
    if only and g["id"] not in only: continue
    L = g["m"]["lines"]; print(f"\n######## {g['id']} {g['a']['k']} @ {g['h']['k']} 라인(홈){L.get('hv')} 기준점{L.get('tv')} 배당 홈/원정 {L.get('ml')}")
    for s in "ah":
        t = g[s]["k"]; R = g[s].get("roster") or {}; kor = {n: v[0] for n, v in R.items()}; ko2 = {v: k for k, v in kor.items()}
        inj = [(x["n"], x["st"], x.get("flag"), x["pts"]) for x in g[s]["inj"] if x.get("rot")]
        outs = [ko2[n] for n, st, fl, _ in inj if n in ko2 and (st == "결장")]
        X = games(t); last = X[-1]; home = s == "h"; here = g["h"]["k"]
        prev = t if last["h"] else last["o"]; rest = (day(D) - day(last["d"])).days - 1
        n4 = 1 + sum((day(D) - day(x["d"])).days <= 3 for x in X)
        kind = f"{'홈' if last['h'] else '원정'}→{'홈' if home else '원정'}"
        print(f"== {t} {'홈' if home else '원정'} | 휴식 {rest}일 {kind} 이동 {km(prev, here)}km 4일 {n4}경기 | 어제/직전 주전 {(g[s].get('load') or {}).get('pl')} 초과 {(g[s].get('load') or {}).get('over')}분")
        print("  결장·불투명:", inj)
        now = [x for x in X if outs and not (set(outs) & x["on"])]
        if outs:
            print(f"  지금 라인업({'·'.join(kor[n] for n in outs)} 모두 없음) {len(now)}경기: {wl([x['m'] for x in now]) if now else '-'} 합계 {avg([x['tot'] for x in now])} | 같은 장소 {wl([x['m'] for x in now if x['h']==home]) if [1 for x in now if x['h']==home] else '없음'}")
            for x in now[-8:]: print("    ", line(x, [], kor))
        print("  최근 6:"); [print("    ", line(x, outs, kor)) for x in X[-6:]]
        b2 = [x for x in X if x["rest"] == 0]; print("  백투백:", wl([x["m"] for x in b2]) if b2 else "-")
    H = [x for x in games(g["h"]["k"]) if x["o"] == g["a"]["k"]]; Kh = {n: v[0] for n, v in (g["h"].get("roster") or {}).items()}; Ka = {n: v[0] for n, v in (g["a"].get("roster") or {}).items()}
    key = lambda R: [n for n, v in sorted(R.items(), key=lambda kv: -(kv[1][2] or 0))[:6]]
    for x in H:
        print(f"  맞대결 {x['d'][5:]} {'홈' if x['h'] else '원정'} 홈팀기준 {x['m']:+} 합{x['tot']} | 홈팀 당시 없던 주축 {[Kh[n] for n in key(g['h']['roster']) if n not in x['on']]} | 원정팀 당시 없던 주축 {[Ka[n] for n in key(g['a']['roster']) if n not in x['oon']]}")

# ── 상대 보정 검산: 상대 수준과 홈·원정을 맞춘 '지금 상태' 비교 (글에는 숫자를 쓰지 않고, 픽과 어긋나는지 확인만 한다) ──
R = {t: 0.0 for d in G for t in d["teams"]}; HC = 2.3
cap = lambda m: max(-25, min(25, m))   # 대승·대패 한 경기에 끌려가지 않게 자른다
def adj(t, xs): 
    v = [cap(x["m"]) + R[x["o"]] - (HC if x["h"] else -HC) for x in xs]; return sum(v)/len(v) if v else None
AL = {t: games(t) for t in R}
for _ in range(60):
    N = {t: adj(t, AL[t]) for t in R}; mu = sum(N.values())/30; R = {t: N[t]-mu for t in R}
print("\n######## 상대 보정 검산 (홈팀 기준 점수 차. 시즌 | 최근10 | 지금 라인업(경기 수) → 홈 라인이 요구하는 차이)")
for g in S["nba"]:
    if only and g["id"] not in only: continue
    out = []
    for s in "ha":
        t = g[s]["k"]; RR = g[s].get("roster") or {}; k2 = {v[0]: n for n, v in RR.items()}
        outs = [k2[x["n"]] for x in g[s]["inj"] if x.get("rot") and x["st"] == "결장" and x["n"] in k2 and (x["pts"] or 0) >= 8]
        now = [x for x in AL[t] if not (set(outs) & x["on"])]
        out.append((R[t], adj(t, AL[t][-10:]), adj(t, now), len(now)))
    h, a = out; f = lambda i: "없음" if h[i] is None or a[i] is None else f"{h[i]-a[i]+HC:+.1f}"
    print(f"{g['id']:8s} 시즌 {f(0)} | 최근10 {f(1)} | 지금 라인업 {f(2)} (홈 {h[3]}경기 {h[2] if h[2] is None else round(h[2],1)}, 원정 {a[3]}경기 {a[2] if a[2] is None else round(a[2],1)}) → 라인 {'미정' if g['m']['lines'].get('hv') is None else format(-g['m']['lines']['hv'], '+')}  배당 {g['m']['lines'].get('ml')}")
