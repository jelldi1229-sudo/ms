"""'오늘도 통하나' 점검: python3 pipeline/basis.py YYYY-MM-DD [경기id ...]
총평 픽의 핵심 기록을 경기별로 열어, 오늘 경기에도 적용되는지 다섯 가지로 본다. D 이전 경기만 쓴다.
talk_manual[D].eye[경기id].basis = {"ml"|"ah"|"ou": {"for": [근거...], "against": [근거...]}}
기록 근거: {"t": "글에 쓴 말", "q": {"team": "GSW", "home": 1|0, "on": [한글이름], "off": [한글이름], "opp": "DEN", "last": 5, "fav": 1, "rest0": 1, "opc": 0.4}, "v": "통함|일부만|안 통함", "why": "왜 그렇게 봤나"}
판정이 안 통함이어도 픽을 자동으로 뒤집지 않는다(22~24일 27경기 시험: 안 통함 18개 중 12개 적중).
기록이 아닌 근거(결장·매치업·몸 상태): {"t": "...", "fact": "결장"} — 오늘 사실이므로 열어 볼 기록이 없다."""
import json, glob, os, sys, datetime as dt, statistics as st
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLG = sorted((d for d in (json.load(open(f)) for f in glob.glob(f"{ROOT}/model/backfill/docs/*.json")) if d.get("status") == "closed" and d["date"] >= "2026-10-20"), key=lambda d: d["date"])
day = dt.date.fromisoformat; ORDER = ["통함", "일부만", "안 통함"]
class Day:
    def __init__(s, D):
        s.D = D; s.G = [g for g in ALLG if g["date"] < D]; s.S = {g["id"]: g for g in json.load(open(f"{ROOT}/site/data/{D}.json"))["nba"]}
        cap = lambda m: max(-25, min(25, m)); T = {t for g in s.G for t in g["teams"]}; R = dict.fromkeys(T, 0.0)
        for _ in range(60):
            N = {}
            for t in T:
                v = [cap(s.mar(g, t)) + R[s.opp(g, t)] - (2.3 if g["home"] == t else -2.3) for g in s.G if t in g["teams"]]; N[t] = sum(v) / len(v)
            mu = sum(N.values()) / len(N); R = {t: N[t] - mu for t in N}
        s.R = R; s.last = {}
        for g in s.G:
            for t in g["teams"]: g.setdefault("_r", {})[t] = (day(g["date"]) - day(s.last[t])).days - 1 if t in s.last else None; s.last[t] = g["date"]
    def opp(s, g, t): return [x for x in g["teams"] if x != t][0]
    def mar(s, g, t): return 2 * g["score"][t] - sum(g["score"].values())
    def on(s, g, t): return {p["n"] for p in g["ps"][t] if p["played"] and p["min"] > 0}
    def rec(s, t, d):
        v = [s.mar(g, t) > 0 for g in s.G if t in g["teams"] and g["date"] < d]; return (sum(v), len(v) - sum(v))
    def side(s, i, t): return next(x for x in "ha" if s.S[i][x]["k"] == t)
    def names(s, i, t): return {v[0]: n for n, v in (s.S[i][s.side(i, t)].get("roster") or {}).items()}
    def find(s, i, q):
        t = q["team"]; K = s.names(i, t); bad = [n for n in q.get("on", []) + q.get("off", []) if n not in K]
        if bad: raise SystemExit(f"{i}: 이름을 못 찾음 {bad} — 로스터 {list(K)}")
        X = []
        for g in s.G:
            if t not in g["teams"]: continue
            o, P = s.opp(g, t), s.on(g, t)
            if "home" in q and (g["home"] == t) != bool(q["home"]): continue
            if q.get("opp") and o != q["opp"]: continue
            if any(K[n] not in P for n in q.get("on", [])) or any(K[n] in P for n in q.get("off", [])): continue
            if q.get("rest0") and g["_r"][t] != 0: continue
            if q.get("fav"):
                sp = ((g.get("lines") or {}).get("close") or {}).get("spread")
                if sp is None or (sp if g["home"] == t else -sp) >= 0: continue
            if q.get("opc"):
                w, l = s.rec(o, g["date"])
                if not w + l or w / (w + l) > q["opc"]: continue
            X.append(g)
        return X[-q["last"]:] if q.get("last") else X
    def judge(s, i, q, good, total=False):
        """good: 이 기록이 q.team 에게 좋은 뜻으로 쓰였나. total: 언오버 근거인가. → (자동 판정, 다른 점, 경기 목록)"""
        t = q["team"]; X = s.find(i, q); E = s.S[i]; me = s.side(i, t); op = E["a" if me == "h" else "h"]["k"]; diff = []
        if not X: return "안 통함", ["해당 경기가 없음"], []
        half = lambda f: sum(map(f, X)) * 2 > len(X)
        for tm in ([t, op] if q.get("opp") else [t]):
            sd = s.side(i, tm); K = s.names(i, tm); I = {x["n"]: x for x in E[sd]["inj"]}
            out = {K[n]: n for n, x in I.items() if x["st"] == "결장" and (x["pts"] or 0) >= 8 and n in K}
            core = {n: v[0] for n, v in (E[sd].get("roster") or {}).items() if isinstance(v[1], list) and (v[1][0] or 0) >= 8 and n not in out}
            was = [n for e, n in out.items() if half(lambda g: e in s.on(g, tm))]; new = [n for e, n in core.items() if half(lambda g: e not in s.on(g, tm))]
            if was: diff.append(f"멤버: 오늘 없는 {'·'.join(was)} 이(가) 뛴 기록")
            if new: diff.append(f"멤버: 오늘 뛰는 {'·'.join(new)} 이(가) 없던 기록")
        if any("멤버" in x for x in diff): diff = ["; ".join(x for x in diff if "멤버" in x)]
        if not total and not q.get("opp"):
            d = st.mean(s.R[s.opp(g, t)] for g in X) - s.R[op]
            if good and d < -3: diff.append(f"상대: 오늘 상대보다 평균 {-d:.1f}점 약한 팀들")
            if not good and d > 3: diff.append(f"상대: 오늘 상대보다 평균 {d:.1f}점 센 팀들")
        old = (day(s.D) - day(st.median_low([g["date"] for g in X]))).days
        if old > 21: diff.append(f"시기: 절반이 {old}일 이상 지난 기록")
        r0 = (day(s.D) - day(s.last[t])).days - 1 == 0; body = []
        if half(lambda g: (g["_r"][t] == 0) != r0): body.append("오늘은 백투백" if r0 else "그때는 대부분 백투백")
        star = [x["n"] for x in E[me]["inj"] if "불투명" in x["st"] and (x["pts"] or 0) >= 15]
        if star: body.append(f"{'·'.join(star)} 몸 상태가 불투명")
        if body: diff.append("몸 상태: " + ", ".join(body))
        if len(X) < 3: diff.append(f"경기 수: {len(X)}경기뿐")
        return ORDER[0 if not diff else 1 if len(diff) <= 2 else 2], diff, X
    def show(s, i, q, X):
        t = q["team"]; m = [s.mar(g, t) for g in X]; cut = (day(s.D) - dt.timedelta(days=21)).isoformat(); a, b = [g for g in X if g["date"] < cut], [g for g in X if g["date"] >= cut]
        w = lambda L: f"{sum(s.mar(g, t) > 0 for g in L)}승 {sum(s.mar(g, t) < 0 for g in L)}패"
        print(f"      {t} {len(X)}경기 {w(X)} | 3주 넘은 것 {w(a)} · 최근 3주 {w(b)}")
        for g in X[-10:]: o = s.opp(g, t); print(f"        {g['date'][5:]} {'홈' if g['home'] == t else '원정'} {o}({'-'.join(map(str, s.rec(o, g['date'])))}) {s.mar(g, t):+} 합{sum(g['score'].values())} 휴식{g['_r'][t]}")
def good_for(E, mk, side, team, against):
    if mk == "ou": return True
    k = E[side]["k"]; return (team == k) != against
if __name__ == "__main__":
    D = sys.argv[1]; only = {x for x in sys.argv[2:] if x != "-q"}; quiet = "-q" in sys.argv; C = Day(D); M = json.load(open(f"{ROOT}/model/talk_manual.json"))[D]; bad = []
    for i, E in C.S.items():
        if only and i not in only: continue
        e = (M.get("eye") or {}).get(i) or {}; B = e.get("basis") or {}
        if not e: continue
        for mk in ("ml", "ah", "ou"):
            b = B.get(mk) or {}
            if not b.get("for"): bad.append(f"{i} {mk}: 핵심 근거를 적지 않음"); continue
            if not b.get("against"): bad.append(f"{i} {mk}: 반대쪽 핵심 근거를 적지 않음")
            for ag, L in ((False, b["for"]), (True, b.get("against") or [])):
                for x in L:
                    tag = f"{i} {mk} {'반대' if ag else '핵심'} '{x.get('t', '')}'"
                    if not x.get("q"):
                        if not x.get("fact"): bad.append(f"{tag}: 기록(q)도 사실(fact)도 아님")
                        continue
                    v, d, X = C.judge(i, x["q"], good_for(E, mk, e[mk]["side"], x["q"]["team"], ag), mk == "ou")
                    if not quiet: print(f"  {tag} → {v}"); [print("      -", z) for z in d]; C.show(i, x["q"], X)
                    if x.get("v") not in ORDER or len(x.get("why") or "") < 10: bad.append(f"{tag}: 판정(v)이나 이유(why)를 적지 않음 (자동 판정 {v})")
                    elif ORDER.index(x["v"]) < ORDER.index(v) and len(x["why"]) < 30: bad.append(f"{tag}: 자동 판정({v})보다 좋게 봤는데 이유가 짧음")
            F = b["for"]
            if all(x.get("q") and x.get("v") == "안 통함" for x in F): bad.append(f"{i} {mk}: 핵심 기록이 모두 안 통함 — 이 이유로 픽을 뒤집지는 않는다. 오늘 적용되는 다른 근거(fact 또는 기록)를 for 에 더 적고, 정말 하나도 없을 때만 그 경기를 처음부터 다시 본다")
    print(f"[오류] {len(bad)}개"); [print(" -", x) for x in bad]; sys.exit(1 if bad else 0)
