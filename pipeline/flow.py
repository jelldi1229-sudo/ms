"""흐름표: python3 pipeline/flow.py YYYY-MM-DD [경기id ...]
라인업 → 결장 기간 → 구간별 흐름 → 왜 이기고 졌나 → 상성(시즌과 최근) → 선수 → 점수·핸디 크기 → 일정 순서로 이어 본다(지침 00-1).
글의 재료를 찾는 용도이고 사이트에는 쓰지 않는다. 자세한 자료는 detail.py.
출력은 compact() 가 줄인다: 같은 설명은 한 번만, 한 경기 안에서 겹치는 경기 줄은 날짜만, 긴 표시말은 짧게(뜻은 맨 앞 [표시말]). 숫자·이름·구간은 빼지 않는다.
한 경기씩 돌리면 설명은 그날 첫 경기에만 나온다. 다른 경기에서도 보려면 끝에 '설명'을 붙인다. 줄이기 전 출력은 '전체'를 붙인다."""
import json, glob, os, sys, re, io, contextlib, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load(D):
    return sorted((d for d in (json.load(open(f)) for f in glob.glob(f"{ROOT}/model/backfill/docs/*.json")) if d.get("status") == "closed" and "2026-10-20" <= d["date"] < D and d.get("ts")), key=lambda d: d["date"])
opp = lambda d, t: next(x for x in d["teams"] if x != t)
mg = lambda d, t: d["score"][t] - d["score"][opp(d, t)]
def played(d, t): return {p["n"] for p in d["ps"][t] if p["played"] and p["min"] > 0}
def absence(X, t, n):
    """n 이 최근 몇 경기를 연속으로 쉬었나, 없던 경기와 있던 경기. 며칠째인지로 기계적으로 나누지 않고 내용을 읽는다. X 는 t 의 경기(날짜순)."""
    k = 0
    for d in reversed(X):
        if n in played(d, t): break
        k += 1
    out = [d for d in X if n not in played(d, t)]; on = [d for d in X if n in played(d, t)]
    return dict(run=k, out=out, on=on)
def wl(L, t):
    M = [mg(d, t) for d in L]
    return f"{sum(m > 0 for m in M)}승{sum(m < 0 for m in M)}패 {sum(M)/len(M):+.1f}" if M else "-"
def cover(d, t):
    c = (d.get("lines") or {}).get("close") or {}; s = c.get("spread")
    if s is None: return None
    s = s if d["home"] == t else -s; r = mg(d, t) + s; return (s, (r > 0) - (r < 0))
def ouu(d):
    c = ((d.get("lines") or {}).get("close") or {}).get("total"); T = sum(d["score"].values()); return None if c is None else (T > c) - (T < c)
def st(L, t):
    """L 경기 묶음의 팀 숫자(공격·수비)."""
    a, b = {}, {}
    for d in L:
        for k, v in d["ts"][t].items(): a[k] = a.get(k, 0) + (v or 0)
        for k, v in d["ts"][opp(d, t)].items(): b[k] = b.get(k, 0) + (v or 0)
    if not a.get("poss"): return None
    p, q, n = a["poss"], b.get("poss") or a["poss"], len(L); r = lambda x, y: 100 * x / y if y else 0
    return dict(공격=r(a["pts"], p), 수비=r(b["pts"], q), 속도=p/n, 삼점=r(a["tpm"], a["tpa"]), 삼점비중=r(a["tpa"], a["fga"]), 상대삼점=r(b["tpm"], b["tpa"]), 상대삼점비중=r(b["tpa"], b["fga"]),
                페인트=r(a["paint"], p), 페인트실점=r(b["paint"], q), 공리=r(a["oreb"], a["oreb"] + b["dreb"]), 공리허용=r(b["oreb"], b["oreb"] + a["dreb"]),
                턴오버=r(a["tov"], p), 뺏기=r(b["tov"], q), 자유투=r(a["fta"], a["fga"]), 자유투허용=r(b["fta"], b["fga"]), 속공=a["fb"]/n, 속공허용=b["fb"]/n, 벤치=a["bench"]/n)
LOW = {"수비", "상대삼점", "상대삼점비중", "페인트실점", "공리허용", "턴오버", "자유투허용", "속공허용"}   # 낮을수록 좋음
def why(d, t):
    """이 경기 승패를 가른 것: 3점·턴오버·공리·자유투·페인트 차이 중 큰 것 둘."""
    a, b = d["ts"][t], d["ts"][opp(d, t)]
    f = {"3점": 3*(a["tpm"]-b["tpm"]), "턴오버": 1.1*(b["tov"]-a["tov"]), "공격리바운드": 1.1*(a["oreb"]-b["oreb"]), "자유투": a["ftm"]-b["ftm"], "페인트존": a["paint"]-b["paint"]}
    s = 1 if mg(d, t) > 0 else -1
    return ", ".join(f"{k} {v:+.0f}점" for k, v in sorted(f.items(), key=lambda kv: -s*kv[1])[:2])
# ---- 출력 줄이기. 계산은 건드리지 않고 찍힌 글만 다듬는다 ----
SHORT = [("평소보다 많이 뛴 날", "많이 뛴 날"), ("유효야투", "eFG"), ("공격리바율", "공리율"), ("수비리바율", "수리율"), ("상대가 내주는 것 시즌", "상대 허용 시즌"), ("턴오버(많은 순)", "턴오버↑"),
         ("(다른 센터 없음)", "(센터X)"), ("두 팀 3점을 시즌만큼 넣었다면", "3점 보정 차"), ("3점을 시즌 수준으로 되돌리면", "3점 보정"), ("100번 공격에 넣은 점수", "100번 득점"), ("내준 점수", "100번 실점"),
         ("공격을 끝낸 것 중 턴오버", "턴오버율"), ("10점 차 이상 승", "10점↑승"), ("경기 연속 쉼(이번 시즌 ", "연속 쉼(시즌 "), ("이 싸움에서 ", "▸"), ("※ 시즌과 최근이 다르다", "※다름"),
         ("수비가 막는 정도(100이면 리그 최고, 0이면 최악, 경기 전 받은 자료라 날짜 확인)", "수비 힘(0~100)"), ("번호와 원래 포지션이 다른 자리", "번호≠포지션"), ("원래 벤치에서 나오던 선수", "원래 벤치"),
         ("메인 핸들러 후보(가드 중 공을 가장 많이 쓰는 쪽)", "메인 핸들러 후보"), ("옆에서 풀어 주는 포워드·센터(핸들러와 다르다)", "보조 조립 F·C"), ("바깥을 열어 주는 선수", "외곽 슛 선수"),
         ("상대 세기까지 보정한 전력", "보정 전력"), ("오늘 상대와 세기가 비슷한 10팀 상대", "비슷한 10팀 상대")]
SHORT8 = [("효율(TS)", "TS"), ("공격리바운드", "공리"), ("리바운드", "리바"), ("어시스트", "어시")]   # [8]에서만
TAIL = [" (오늘 상성·결장으로 위인지 아래인지 판단)", ". 어시스트가 많다고 포워드·센터를 메인 핸들러로 쓰지 않는다. 뉴스와 [18]의 볼 소유로 확인한다",
        "  ← 여기서 안 바뀌었으면 선발 다섯의 합만 보고 '라인업 성격이 바뀌었다'고 쓰지 않는다", ", 이동 거리는 factsheet.py"]   # 줄 끝마다 붙던 같은 말. 설명에 한 번만
NOTE = ("→ eye.", "※ 이 답이 핸디", "(이번 시즌 ", "공격 리바운드는 핸디의", "3점은 개수로", "순위는 모두 '많은 순'", "↓ 그 결과가 나온 날")   # 어느 경기나 똑같은 설명 줄
KEEP = {"26", "30", "31"}   # eye.order·eye.form 에 이름을 그대로 옮겨 적는 구간은 표시말을 바꾸지 않는다
def legend():
    return ("[표시말] " + " / ".join(f"{b} = {a.strip()}" for a, b in SHORT + SHORT8) + "\n  목록에 날짜만 있으면 같은 구간·같은 팀 위쪽에서 그 날짜로 처음 나온 바로 그 경기, '위와 같은 경기'는 같은 팀 위쪽에 줄이 있는 경기다. [22]의 시즌 성적은 팀마다 첫 줄에만 있다. [8] 순위의 분모는 제목에 있다"
            "\n[줄마다 붙던 말] [17]" + TAIL[0] + " / [21] 메인 핸들러" + TAIL[1] + " / [21] 실제로도" + TAIL[2] + " / [7]" + TAIL[3][1:])
def compact(txt, told, notes=True):
    """한 경기 출력(txt)을 줄인다. told: 이미 찍은 설명(경기끼리 함께 쓴다). notes=False 면 설명을 안 찍는다."""
    out, sec, game, item, head, rec22 = [], "", {}, {}, set(), None
    def once(x):
        if x in told or not notes: return False
        told.add(x); return True
    m8 = re.findall(r"\(\d+/(\d+)위\)", txt); den = max(set(m8), key=m8.count) if m8 else None
    skip, old = [], set()
    def flush():
        if skip: out.append("  위와 같은 경기: " + ", ".join(skip)); skip.clear()
    for l in txt.split("\n"):
        b = l.strip()
        if not b: continue
        if re.match(r"\d\d-\d\d (홈|원정) \S+\(\d+승\d+패\)", b):   # [9]·[10] 경기 줄: 같은 팀에서 이미 나왔으면 날짜만
            if game.get(b): skip.append(b[:5]); continue
            game[b] = 1
        flush()
        h = re.match(r"(?:=== )?\[(\d+)[ \]]", b)
        if h: sec = h.group(1); item, old = {}, set(); rec22 = None
        elif b.startswith("=== "): game = {}
        elif b.startswith("-- "): item, old = {}, set()   # 팀이 바뀜
        if b.startswith(NOTE):
            if once(b): out.append("  " + b)
            continue
        x = re.match(r"(=== \[\d+ [^\]]*\])(?: (기준점 \S+) —| (.+? / .+? \+[\d.]+)\.| (\S.*? @ .+?)\.)? (.+)", b)   # 제목의 설명
        if x:
            fact = x[2] or x[3] or x[4]; b = x[1] + (" " + fact if fact else "") + (" " + x[5] if once(x[5]) else ""); out.append(b); continue
        x = re.match(r"(\[9 .+?\]) (왜 이기고 .+)", b) or re.match(r"(\[8 .+?\] .+?\)) (— .+)", b)
        if x: b = x[1] + (" " + x[2] if once(x[2]) else "")
        if sec == "8" and den: b = b.replace(f"/{den}위)", "위)"); b += f" (순위 분모 {den}, 다르면 따로 적음)" if b.startswith("[8") else ""
        if b.startswith("구간 "):   # 표 머리글은 경기마다 한 번
            if b in head: continue
            head.add(b)
        for t in TAIL: b = b.replace(t.strip() if b.endswith(t.strip()) else t, "").rstrip()
        if sec == "22":
            x = re.search(r" \(시즌 \d+승\d+패 \S+\)", b)
            if x and x[0] == rec22: b = b.replace(x[0], "")
            elif x: rec22 = x[0]
        def cut(m):   # 날짜로 시작하는 목록: 같은 구간에서 똑같은 항목은 날짜만
            return m[1] if item.setdefault(m[1], m[0]) == m[0] and m[0] in old else (old.add(m[0]), m[0])[1]
        if sec not in ("3", "9", "10"): b = re.sub(r"(?<![\d-])(\d\d-\d\d)(?:홈|원| 홈| 원정)? [A-Z]{3}(?:\([^)]*\))?(?: [+-][\d.]+ →)? [+-]\d+(?:\([^)]*\))?(?=,|$)", cut, b)
        if sec not in KEEP:
            for a, c in SHORT + (SHORT8 if sec == "8" else []): b = b.replace(a, c)
        if "예상 선발" not in b: b = re.sub(r"""\[((?:'[^']*'|"[^"]*")(?:, (?:'[^']*'|"[^"]*"))*)\]""", lambda m: re.sub(r"""(?:^|(?<=, ))['"]|['"](?=, |$)""", "", m[1]), b)
        ind = len(l) - len(l.lstrip()); out.append(" " * min((ind + 1) // 2, 3) + re.sub(r" {2,}", " ", b))
    flush(); return "\n".join(out)
def main():
    import detail as DT, flow as FW
    D = sys.argv[1]; only = set(sys.argv[2:]); raw, full = "전체" in only, "설명" in only; only -= {"전체", "설명"}; G = load(D); S = json.load(open(f"{ROOT}/site/data/{D}.json"))
    TK = (json.load(open(f"{ROOT}/model/talk_manual.json")).get(D) or {}).get("eye") or {}
    T = sorted({t for d in G for t in d["teams"]}); A = {t: [d for d in G if t in d["teams"]] for t in T}; Z = {t: st(A[t], t) for t in T}
    rk = lambda t, k: 1 + sum((Z[x][k] < Z[t][k]) if k in LOW else (Z[x][k] > Z[t][k]) for x in T)
    LG = DT.league(G)
    rec = lambda t, b: (lambda v: f"{sum(v)}-{len(v)-sum(v)}")([mg(d, t) > 0 for d in A[t] if d["date"] < b])
    def one(g):
        L = g["m"]["lines"]; hv, tv = L.get("hv"), L.get("tv"); print(f"\n######## {g['id']} {g['a']['n']} @ {g['h']['n']} 라인(홈) {hv} 기준점 {tv} 배당 {L.get('ml')}")
        lu = (TK.get(g["id"]) or {}).get("lineup") or {}
        DT.style(g, A, FW)
        for s in "ah":
            t = g[s]["k"]; o = g["h" if s == "a" else "a"]["k"]; X = A[t]; R = g[s].get("roster") or {}; kor = {n: v[0] for n, v in R.items()}; en = {v: n for n, v in kor.items()}
            print(f"\n=== {g[s]['n']} ({'홈' if s=='h' else '원정'}) 예상 선발 {lu.get(s) or [kor.get(p['n'], p['n']) for p in X[-1]['ps'][t] if p.get('starter')]}")
            gone, long = set(), []
            print("[1 결장]")
            for x in g[s]["inj"]:
                n = en.get(x["n"])
                if not n or (x.get("min") or 0) < 10: continue
                q = absence(X, t, n)
                if x["st"] == "결장": gone.add(n)
                if q["run"] >= 5 or (x["st"] == "결장" and len(q["out"]) >= 5): long.append(n)
                print(f"  {x['n']}({x.get('pts')}점 {x.get('min')}분) {x['st']} {x.get('flag') or ''} | {q['run']}경기 연속 쉼(이번 시즌 {len(q['out'])}경기 결장) | 없이 {wl(q['out'], t)} · 있을 때 {wl(q['on'], t)}")
            base = [d for d in X if not (gone & played(d, t))]
            print(f"[2 흐름] 오늘 결장자 없이 치른 경기 {len(base)}: {wl(base, t)} | 홈 {wl([d for d in base if d['home']==t], t)} · 원정 {wl([d for d in base if d['home']!=t], t)}")
            k = 0; w = mg(X[-1], t) > 0
            for d in reversed(X):
                if (mg(d, t) > 0) != w: break
                k += 1
            print(f"  지금 {k}연{'승' if w else '패'}" + ("" if k > 1 else f" (직전까지 반대 흐름을 끊음)"))
            keys = ["공격", "수비", "속도", "삼점", "상대삼점", "페인트", "페인트실점", "공리", "공리허용", "턴오버", "뺏기", "자유투", "벤치"]
            print("  구간      승패득실        상대승률 핸디  언오버(오버) 합계 | " + " ".join(keys))
            for nm, W in [(f"최근{n}", X[-n:]) for n in (2, 3, 5, 10, 15)] + [("시즌", X)] + ([("오늘멤버", base)] if 3 <= len(base) < len(X) else []):
                z = st(W, t); cv = [c for c in (cover(d, t) for d in W) if c]; ov = [u for u in map(ouu, W) if u is not None]
                op = [sum(mg(e, opp(d, t)) > 0 for e in A[opp(d, t)]) / len(A[opp(d, t)]) for d in W]
                print(f"  {nm:5s} {wl(W, t):14s} {sum(op)/len(op):.3f} {sum(c[1]>0 for c in cv)}/{len(cv)} {sum(u>0 for u in ov)}/{len(ov)} {sum(sum(d['score'].values()) for d in W)/len(W):.0f} | " + " ".join(f"{z[q]:.1f}" + (f"({rk(t, q)}위)" if nm == "시즌" else "") for q in keys))
            star = [n for n in gone if (R.get(n) or [0, 0, 0])[2] and R[n][2] >= 8]
            if star:   # 구간 기록에 오늘 빠지는 선수가 뛴 경기가 섞였는지
                mix = lambda W: " · ".join(f"{kor[n]} {sum(n in played(d, t) for d in W)}" for n in star if any(n in played(d, t) for d in W)) or "없음"
                print("  !! 섞임(오늘 빠지는 선수가 뛴 경기 수): " + " | ".join(f"최근{n} {mix(X[-n:])}" for n in (5, 10, 15)))
                for n in star:
                    out = [d for d in X if n not in played(d, t)]
                    if 0 < len(out) < len(X): print(f"     {kor[n]} 없던 경기만: 최근6 {wl(out[-6:], t)}" + (f" | 그 전 {len(out)-6}경기 {wl(out[:-6], t)}" if len(out) > 6 else ""))
            print("[3 왜 이겼고 졌나] 최근 6경기")
            for d in X[-6:]:
                note = ("연장 " if len(d.get("periods") or {}) > 4 else "") + ("백투백 " if any((dt.date.fromisoformat(d["date"]) - dt.date.fromisoformat(z["date"])).days == 1 for z in X) else "") + (f"뜀 {[kor[n] for n in star if n in played(d, t)]}" if any(n in played(d, t) for n in star) else "")
                e = opp(d, t); c = cover(d, t); miss = [kor[n] for n in kor if n not in played(d, t) and (R[n][2] if len(R[n]) > 2 and isinstance(R[n][2], (int, float)) else 0) >= 20 and n not in gone]
                print(f"  {d['date'][5:]} {'홈' if d['home']==t else '원정'} {e}({rec(e, d['date'])}) {d['score'][t]}-{d['score'][e]} {'라인 %+g %s' % (c[0], {1:'덮음',0:'적특',-1:'못덮음'}[c[1]]) if c else ''} | {why(d, t)} | 상대 수비: 3점 허용 {rk(e,'상대삼점')}위 페인트 {rk(e,'페인트실점')}위" + (f" | 그날 빠짐 {miss}" if miss else "") + (f" | {note}" if note else ""))
            print(f"[4 상성] {g[s]['n']} 공격 → 상대 수비 (시즌 순위 | 최근10 | 최근5)")
            z10, z5, y10, y5 = st(X[-10:], t), st(X[-5:], t), st(A[o][-10:], o), st(A[o][-5:], o)
            for a, b, nm in (("삼점", "상대삼점", "3점 성공률"), ("삼점비중", "상대삼점비중", "3점 비중"), ("페인트", "페인트실점", "페인트존"), ("공리", "공리허용", "공격 리바운드"), ("턴오버", "뺏기", "턴오버"), ("자유투", "자유투허용", "자유투"), ("속공", "속공허용", "속공")):
                print(f"  {nm}: {Z[t][a]:.1f}({rk(t,a)}위) vs {Z[o][b]:.1f}({rk(o,b)}위) | {z10[a]:.1f} vs {y10[b]:.1f} | {z5[a]:.1f} vs {y5[b]:.1f}")
            f = [Z[opp(d, t)]["상대삼점"] for d in X[-5:]]; f2 = [Z[opp(d, t)]["페인트실점"] for d in X[-5:]]
            print(f"  최근 5경기 상대의 시즌 수비: 3점 허용 {sum(f)/5:.1f} (오늘 상대 {Z[o]['상대삼점']:.1f}) · 페인트 실점 {sum(f2)/5:.1f} (오늘 상대 {Z[o]['페인트실점']:.1f})")
            print("[5 선수] 오늘 뛸 선수 — 시즌 / 최근5 (분 점 3점 공리 수리 스틸+블록 어시)")
            P = {}
            for d in X:
                for p in d["ps"][t]:
                    if p["played"] and p["min"] > 0: P.setdefault(p["n"], []).append(p)
            tot = 0
            rows = [(n, v) for n, v in P.items() if n not in gone and (n in played(X[-1], t) or n in played(X[-2], t) or kor.get(n) in (lu.get(s) or []))]
            for n, v in sorted(rows, key=lambda nv: -sum(p["min"] for p in nv[1][-5:]) / len(nv[1][-5:]))[:10]:
                def ln(u):
                    q = lambda k: sum(p.get(k) or 0 for p in u)/len(u); return f"{q('min'):.0f}분 {q('pts'):.1f}점 {q('tpm'):.1f}/{q('tpa'):.1f} {q('oreb'):.1f} {q('reb')-q('oreb'):.1f} {q('stl')+q('blk'):.1f} {q('ast'):.1f}"
                tot += sum(p.get("oreb") or 0 for p in v[-5:])/len(v[-5:]); print(f"  {'*' if kor.get(n) in (lu.get(s) or []) else ' '}{kor.get(n, n)}[{v[-1]['pos']}] {ln(v)} / {ln(v[-5:])}")
            tm = sum(d["ts"][t]["oreb"] for d in X)/len(X); los = [(kor.get(n, n), round(sum(p.get('oreb') or 0 for p in P[n])/len(P[n]), 1)) for n in gone if n in P]
            print(f"  공격 리바운드: 팀 시즌 {tm:.1f}개, 오늘 빠지는 선수 몫 {los}, 오늘 뛸 선수 최근5 합 {tot:.1f}개")
            print("[6 점수와 핸디 크기]")
            ln_ = (hv if s == "h" else -hv) if hv is not None else None
            if ln_ is not None:
                M = [mg(d, t) for d in (base if len(base) >= 5 else X)]
                if ln_ < 0: print(f"  오늘 {ln_:+g}: {'오늘 멤버' if len(base)>=5 else '시즌'} {len(M)}경기 중 이만큼 이긴 경기 {sum(m > -ln_ for m in M)}, 이기고도 못 넘은 경기 {sum(0 < m <= -ln_ for m in M)}, 진 경기 {sum(m < 0 for m in M)}")
                else: print(f"  오늘 {ln_:+g}: {'오늘 멤버' if len(base)>=5 else '시즌'} {len(M)}경기 중 이긴 경기 {sum(m > 0 for m in M)}, 지고도 이 안에서 버틴 경기 {sum(-ln_ < m < 0 for m in M)}, 넘게 진 경기 {sum(m <= -ln_ for m in M)}")
            for lo, hi, nm in ((-99, -7.5, "크게 줄 때(-8 이상)"), (-7.5, 0, "작게 줄 때"), (0, 7.5, "작게 받을 때"), (7.5, 99, "크게 받을 때(+8 이상)")):
                c = [cover(d, t) for d in X]; c = [x for x in c if x and lo <= x[0] < hi]
                if c: print(f"  {nm} 핸디 {sum(x[1]>0 for x in c)}/{len(c)}", end=" ·")
            print(f"\n  최근 6경기 점수(내 점수-상대, 합계/기준점): " + ", ".join(f"{d['score'][t]}-{d['score'][opp(d,t)]}({sum(d['score'].values())}/{((d.get('lines') or {}).get('close') or {}).get('total')})" for d in X[-6:]))
            q4 = [d["periods"]["4"][t]-d["periods"]["4"][opp(d, t)] for d in X[-10:] if "4" in d["periods"]]
            print(f"  최근10 4쿼터 득실 {sum(q4)/len(q4):+.1f}")
            r = (dt.date.fromisoformat(D)-dt.date.fromisoformat(X[-1]["date"])).days-1; ld = g[s].get("load") or {}
            print(f"[7 일정] 휴식 {r}일, 직전 {'홈' if X[-1]['home']==t else '원정'}, 직전 주전 시간 {ld.get('pl')} (평소보다 {ld.get('over')}분), 이동 거리는 factsheet.py")
            DT.show(g, s, A, Z, rk, LG, FW, DT.heights(t))
        DT.totals(g, A, rk, FW)
        DT.roles(g, A, FW); DT.chain(g, A, FW); DT.slots(g, A, FW); DT.perim(g, A, FW); DT.remain(g, A, FW); DT.shape(g, A, FW, lu); DT.fights(g, A, FW, lu); DT.cover_side(g, A, FW); DT.h2h(g, A, FW); DT.notes(g, A, FW); DT.order(g, A, FW, D); DT.stretch(g, A, FW); __import__("duel").show(g, A, FW, lu); __import__("form").show(g, A, FW, lu); __import__("scene").show(g, A, FW); __import__("betman").show(g, G); __import__("guard").show(g)
    todo = [g for g in S["nba"] if not only or g["id"] in only]; told = set(); first = S["nba"][0]["id"] if S["nba"] else None
    if raw:
        for g in todo: one(g)
        return
    notes = full or len(todo) > 1 or any(g["id"] == first for g in todo)
    if todo: print(legend())
    if todo and not notes: print(f"[설명] 구간 읽는 법은 그날 첫 경기({first}) 출력에 한 번 나온다. 안 읽었으면: python3 pipeline/flow.py {D} {todo[0]['id']} 설명")
    for g in todo:
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf): one(g)
        except BaseException: print(buf.getvalue()); raise   # 중간에 멈추면 찍힌 데까지 그대로 보여 준다
        print("\n" + compact(buf.getvalue(), told, notes))
if __name__ == "__main__": main()
