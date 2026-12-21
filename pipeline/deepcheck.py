"""세부 점검 (12/22) → site/data/<날짜>.json 의 경기마다 g["deep"] = {a, h, mu}
그 경기 시작 전까지의 이번 시즌 박스스코어(model/backfill/docs)와 경기 기록 집계(pbp_agg)만 쓴다.
항목: 불투명·결장 선수가 있을 때/없을 때, 벤치 구간, 파울·자유투, 최근 경기 내용(상대 수준), 오늘 상대 같은 유형 상대 전적,
합류 선수 전후 동료 변화, 백투백 전적과 어제 휴식·출전시간, 접전, 3점 기복, 핸디·언오버 성적, 친정팀, 맞대결. 숫자만 계산하고 픽은 바꾸지 않는다."""
import json, os, glob, sys, datetime as dt
from collections import defaultdict
from common import MODEL, BACK, DATA, KO as TK, load, save

DOCS = []
for f in glob.glob(os.path.join(BACK, "docs/*.json")):
    d = load(f)
    if d and d.get("status") == "closed" and d.get("start") and d.get("ts") and d.get("ps"): DOCS.append(d)
DOCS.sort(key=lambda d: d["start"])
AGG = load(os.path.join(BACK, "pbp_agg.json"), {}) or {}
KO = load(os.path.join(MODEL, "names_ko.json"), {}) or {}
ko = lambda n: KO.get(n, n)
av = lambda L: sum(L) / len(L) if L else None
r1 = lambda x: None if x is None else round(x, 1)
pc = lambda a, b: round(100 * a / b, 1) if b else None
kst = lambda s: (dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ") + dt.timedelta(hours=9))

def games(t, before):
    out = []
    for d in DOCS:
        if d["start"] >= before: break
        if t not in (d["home"], d["away"]): continue
        o = d["away"] if d["home"] == t else d["home"]
        if t not in d["ts"] or o not in d["ts"] or t not in d["ps"]: continue
        sp = ((d.get("lines") or {}).get("close") or {})
        hs = sp.get("spread")
        out.append(dict(d=d, t=t, o=o, home=d["home"] == t, m=d["score"][t] - d["score"][o], tot=d["score"][t] + d["score"][o], sp=None if hs is None else (hs if d["home"] == t else -hs), tv=sp.get("total"),
                        me=d["ts"][t], op=d["ts"][o], day=kst(d["start"]).date(), P={p["n"]: p for p in d["ps"][t] if p.get("played") and p.get("min")}, OP={p["n"]: p for p in d["ps"].get(o, []) if p.get("played") and p.get("min")}))
    for i, g in enumerate(out): g["rest"] = (g["day"] - out[i - 1]["day"]).days - 1 if i else 9
    return out
def rec(L):
    if not L: return None
    return dict(w=sum(g["m"] > 0 for g in L), l=sum(g["m"] < 0 for g in L), m=r1(av([g["m"] for g in L])))
def ats(L):
    L = [g for g in L if g["sp"] is not None and g["m"] + g["sp"] != 0]; return dict(w=sum(g["m"] + g["sp"] > 0 for g in L), n=len(L)) if L else None
def ovr(L):
    L = [g for g in L if g["tv"] and g["tot"] != g["tv"]]; return dict(o=sum(g["tot"] > g["tv"] for g in L), n=len(L)) if L else None
def tsum(L, k, s="me"): return sum(g[s].get(k) or 0 for g in L)
def pavg(L, n, k): 
    X = [g["P"][n] for g in L if n in g["P"]]; return av([x.get(k) or 0 for x in X])
def ts_pct(L, n):
    X = [g["P"][n] for g in L if n in g["P"]]; p = sum(x["pts"] for x in X); a = sum(x["fga"] + .44 * x["fta"] for x in X); return pc(p, 2 * a)

def league(before):   # 30팀 지표와 순위
    T = {}
    for t in {x for d in DOCS if d["start"] < before for x in (d["home"], d["away"])}:
        L = games(t, before)
        if len(L) < 5: continue
        n = len(L); poss = tsum(L, "poss") or 1; oposs = tsum(L, "poss", "op") or 1
        bm = sum(p["min"] for g in L for p in g["P"].values() if not p["starter"]) or 1; sm = sum(p["min"] for g in L for p in g["P"].values() if p["starter"]) or 1
        bpts = [sum(p["pts"] for p in g["P"].values() if not p["starter"]) for g in L]; obp = [sum(p["pts"] for p in g["OP"].values() if not p["starter"]) for g in L]
        T[t] = dict(n=n, win=sum(g["m"] > 0 for g in L) / n, net=av([g["m"] for g in L]), ortg=100 * sum(g["d"]["score"][t] for g in L) / poss, drtg=100 * sum(g["d"]["score"][g["o"]] for g in L) / oposs, pace=poss / n,
            tpar=tsum(L, "tpa") / (tsum(L, "fga") or 1), oreb=tsum(L, "oreb") / ((tsum(L, "oreb") + tsum(L, "dreb", "op")) or 1), ftov=tsum(L, "tov", "op") / oposs, paint=tsum(L, "paint") / poss, tp=tsum(L, "tpm") / (tsum(L, "tpa") or 1),
            pf=tsum(L, "pf") / n, fta=tsum(L, "fta") / n, ofta=tsum(L, "fta", "op") / n, ftp=tsum(L, "ftm") / (tsum(L, "fta") or 1),
            bpts=av(bpts), obpts=av(obp), bmin=bm / n, bnet=48 * sum(p["pm"] for g in L for p in g["P"].values() if not p["starter"]) / bm, snet=48 * sum(p["pm"] for g in L for p in g["P"].values() if p["starter"]) / sm)
    RK = {}
    if not T: return T, RK
    for k in next(iter(T.values())):
        for i, t in enumerate(sorted(T, key=lambda t: -T[t][k])): RK.setdefault(t, {})[k] = i + 1   # 1 = 가장 높음/많음
    return T, RK
TRAIT = [("drtg", False, "수비 효율 상위 10팀"), ("ortg", True, "공격 효율 상위 10팀"), ("pace", True, "빠른 상위 10팀"), ("pace", False, "느린 하위 10팀"), ("tpar", True, "3점을 많이 쏘는 상위 10팀"),
         ("oreb", True, "공격 리바운드 상위 10팀"), ("ftov", True, "턴오버를 많이 뺏는 상위 10팀"), ("paint", True, "페인트존 득점 상위 10팀")]
def has(RK, t, k, hi): r = (RK.get(t) or {}).get(k); return r is not None and (r <= 10 if hi else r >= 21)

def side(t, o, ply, proj, mnp, gone, before, T, RK, oL):
    L = games(t, before); n = len(L)
    if n < 5: return None
    today = kst(before).date(); L5, L10 = L[-5:], L[-10:]; X = {}
    en = {ko(p["n"]): p["n"] for g in L for p in g["d"]["ps"][t]}
    st = {en.get(p["n"], p["n"]): p.get("st") or "" for p in ply}
    for x in mnp or []:   # 로토와이어 결장·불투명 명단도 합친다
        k = en.get(x[0], x[0])
        if not st.get(k): st[k] = {"Out": "결장", "OFS": "결장", "Doubt": "출전 어려움", "Ques": "출전 불투명", "GTD": "출전 불투명"}.get(x[1], "")
    out = {k for k, v in st.items() if "결장" in v}; gtd = {k for k, v in st.items() if "불투명" in v or "어려움" in v}
    last = {}   # 그 선수가 가장 최근 뛴 팀 — 떠난 선수는 뺀다
    for d in DOCS:
        if d["start"] >= before: break
        for u, v in d["ps"].items():
            for p in v:
                if p.get("played"): last[p["n"]] = u
    left = {nm for nm, u in last.items() if u != t} | {en.get(x, x) for x in gone or []}
    # 1) 불투명·결장 선수: 뛸 때/없을 때
    W = []
    for nm in list(gtd) + list(out):
        idx = [i for i, g in enumerate(L) if nm in g["P"]]
        if not idx: continue
        S = L[idx[0]:]; on = [g for g in S if nm in g["P"]]; of = [g for g in S if nm not in g["P"]]
        if (pavg(on, nm, "min") or 0) < 15: continue
        q = dict(n=ko(nm), st=st[nm], gp=len(on), pts=r1(pavg(on, nm, "pts")), min=r1(pavg(on, nm, "min")), on=rec(on), off=rec(of), miss10=sum(nm not in g["P"] for g in L10),
                 on_pf=r1(av([g["d"]["score"][t] for g in on])), on_pa=r1(av([g["d"]["score"][g["o"]] for g in on])), off_pf=r1(av([g["d"]["score"][t] for g in of])), off_pa=r1(av([g["d"]["score"][g["o"]] for g in of])))
        if len(of) >= 2:   # 빠졌을 때 누가 채우나
            up = []
            for m in {p for g in of for p in g["P"]} - out:
                a, b = [g for g in on if m in g["P"]], [g for g in of if m in g["P"]]
                if len(a) >= 3 and len(b) >= 2:
                    dm, dp = pavg(b, m, "min") - pavg(a, m, "min"), pavg(b, m, "pts") - pavg(a, m, "pts")
                    if dm >= 4 or dp >= 4: up.append([ko(m), r1(pavg(a, m, "min")), r1(pavg(b, m, "min")), r1(pavg(a, m, "pts")), r1(pavg(b, m, "pts")), len(b)])
            q["up"] = sorted(up, key=lambda x: -(x[4] - x[3]))[:3]
        W.append(q)
    X["who"] = sorted(W, key=lambda q: ("결장" in q["st"], -(q["pts"] or 0)))
    # 2) 벤치 구간
    pj = {en.get(x[1], x[1]) for x in (proj or [])}; av_b = []
    for nm in {p for g in L10 for p in g["P"]}:
        if nm in pj or nm in out or nm in left: continue
        k = sum(nm in g["P"] for g in L10); mn = pavg(L10, nm, "min")
        if k >= 3 and mn >= 10: av_b.append([ko(nm), r1(mn), r1(pavg(L10, nm, "pts")), "불투명" if nm in gtd else ""])
    av_b.sort(key=lambda x: -x[2]); z = T[t]
    X["bench"] = dict(pts=r1(z["bpts"]), rk=RK[t]["bpts"], opts=r1(z["obpts"]), net=r1(z["bnet"]), net_rk=RK[t]["bnet"], snet=r1(z["snet"]), snet_rk=RK[t]["snet"], l10=r1(av([sum(p["pts"] for p in g["P"].values() if not p["starter"]) for g in L10])),
                      today=av_b[:5], today_pts=r1(sum(x[2] for x in av_b[:5])), lost=[ko(x) for x in out if sum(x in g["P"] and not g["P"][x]["starter"] for g in L) >= 5])
    # 3) 파울·자유투
    fb = []
    for nm in {p for g in L10 for p in g["P"]} - out - left:
        G_ = [g["P"][nm] for g in L if nm in g["P"]]; mn = av([p["min"] for p in G_])
        if len(G_) >= 5 and mn >= 20 and 36 * av([p["pf"] for p in G_]) / mn >= 4.2: fb.append([ko(nm), r1(av([p["pf"] for p in G_])), sum(p["pf"] >= 5 for p in G_), len(G_)])
    fs = []
    for nm in {p for g in L10 for p in g["P"]} - out - left:
        a, m = sum(g["P"][nm]["fta"] for g in L if nm in g["P"]), sum(g["P"][nm]["ftm"] for g in L if nm in g["P"]); k = sum(nm in g["P"] for g in L)
        if k >= 5 and a / k >= 4: fs.append([ko(nm), r1(a / k), pc(m, a)])
    X["ft"] = dict(pf=r1(z["pf"]), pf_rk=RK[t]["pf"], fta=r1(z["fta"]), fta_rk=RK[t]["fta"], ofta=r1(z["ofta"]), ofta_rk=RK[t]["ofta"], ftp=round(100 * z["ftp"], 1), ftp_rk=RK[t]["ftp"], big=sorted(fb, key=lambda x: -x[2])[:3], shoot=sorted(fs, key=lambda x: -x[1])[:3])
    # 4) 최근 경기 내용: 상대 수준, 이길 경기 이겼나
    X["last5"] = [dict(d=g["day"].strftime("%m/%d"), o=g["o"], ow=round(T[g["o"]]["win"], 3), onet=r1(T[g["o"]]["net"]), ha="홈" if g["home"] else "원정", sc=f"{g['d']['score'][t]}-{g['d']['score'][g['o']]}", m=g["m"], sp=g["sp"], cov=None if g["sp"] is None or g["m"] + g["sp"] == 0 else g["m"] + g["sp"] > 0) for g in L5 if g["o"] in T]
    fav, dog = [g for g in L if g["sp"] is not None and g["sp"] < 0], [g for g in L if g["sp"] is not None and g["sp"] > 0]
    X["form"] = dict(fav=rec(fav), dog=rec(dog), fav10=rec([g for g in L10 if g["sp"] is not None and g["sp"] < 0]), dog10=rec([g for g in L10 if g["sp"] is not None and g["sp"] > 0]),
                     strong=rec([g for g in L if g["o"] in T and T[g["o"]]["win"] >= .6]), weak=rec([g for g in L if g["o"] in T and T[g["o"]]["win"] <= .4]), opp10=r1(av([T[g["o"]]["net"] for g in L10 if g["o"] in T])), adj10=r1(av([g["m"] + T[g["o"]]["net"] for g in L10 if g["o"] in T])))
    # 5) 오늘 상대와 같은 유형 상대 전적
    X["type"] = [dict(k=lab, **rec(Z), ats=ats(Z), n=len(Z)) for k, hi, lab in TRAIT if has(RK, o, k, hi) for Z in [[g for g in L if has(RK, g["o"], k, hi)]] if len(Z) >= 3]
    # 6) 합류 선수 전후 동료 변화
    J = []
    for nm in {p for g in L5 for p in g["P"]} - left:
        i0 = next(i for i, g in enumerate(L) if nm in g["P"]); prev = [d for d in DOCS if d["start"] < L[i0]["d"]["start"] and any(p["n"] == nm and p.get("played") for u, v in d["ps"].items() if u != t for p in v)]
        if not prev or i0 < 5: continue
        B = L[max(0, i0 - 15):i0]; A = [g for g in L[i0:] if nm in g["P"]]
        if len(A) < 3 or (pavg(A, nm, "min") or 0) < 15: continue
        ch = []
        for m in {p for g in A for p in g["P"]} - {nm}:
            a, b = [g for g in A if m in g["P"]], [g for g in B if m in g["P"]]
            if len(a) >= 3 and len(b) >= 5 and pavg(b, m, "min") >= 18 and abs(pavg(a, m, "pts") - pavg(b, m, "pts")) >= 3.5: ch.append([ko(m), r1(pavg(b, m, "pts")), r1(pavg(a, m, "pts")), ts_pct(b, m), ts_pct(a, m), r1(pavg(b, m, "ast")), r1(pavg(a, m, "ast"))])
        J.append(dict(n=ko(nm), frm=prev[-1]["home"] if any(p["n"] == nm for p in prev[-1]["ps"].get(prev[-1]["home"], [])) else prev[-1]["away"], since=A[0]["day"].strftime("%m/%d"), rec=rec(A), before=rec(B), pts=r1(pavg(A, nm, "pts")), ast=r1(pavg(A, nm, "ast")), ch=sorted(ch, key=lambda x: -abs(x[2] - x[1]))[:4], out=nm in out))
    X["join"] = J; X["ex"] = [j["n"] for j in J if j["frm"] == o]   # 친정팀 상대
    # 최근 5경기에 득점·출전이 크게 바뀐 선수
    hot = []
    for nm in {p for g in L5 for p in g["P"]} - out - left:
        a, b = [g for g in L5 if nm in g["P"]], [g for g in L[:-5] if nm in g["P"]]
        if len(a) >= 3 and len(b) >= 5 and pavg(b, nm, "min") >= 12:
            dp, dm = pavg(a, nm, "pts") - pavg(b, nm, "pts"), pavg(a, nm, "min") - pavg(b, nm, "min")
            if abs(dp) >= 5 or abs(dm) >= 7: hot.append([ko(nm), r1(pavg(b, nm, "pts")), r1(pavg(a, nm, "pts")), r1(pavg(b, nm, "min")), r1(pavg(a, nm, "min")), ts_pct(b, nm), ts_pct(a, nm)])
    X["hot"] = sorted(hot, key=lambda x: -abs(x[2] - x[1]))[:4]
    # 7) 일정: 백투백 전적, 어제 쉰 선수, 4일 3경기
    b2 = [g for g in L if g["rest"] == 0]; rest = (today - L[-1]["day"]).days - 1; Y = L[-1]
    s = dict(rest=rest, b2b=rest == 0, rec=rec(b2), ats=ats(b2), ou=ovr(b2), in4=sum((today - g["day"]).days <= 3 for g in L[-4:]) + 1)
    # 백투백 종류: 어제→오늘 장소(홈홈·홈원정·원정홈·원정원정)별 전적. 종류가 다르면 이동 부담이 다르다
    pl = lambda q: "홈" if q else "원정"; bk = [(pl(L[i - 1]["home"]) + "→" + pl(g["home"]), g) for i, g in enumerate(L) if i and g["rest"] == 0]
    s["kinds"] = {k: dict(rec=rec([g for q, g in bk if q == k]), ats=ats([g for q, g in bk if q == k])) for k in ("홈→홈", "홈→원정", "원정→홈", "원정→원정") if any(q == k for q, g in bk)}
    if rest == 0: s["kind"] = pl(Y["home"]) + "→" + pl(oL["home_t"])
    if rest <= 1:
        main = {nm for nm in {p for g in L10 for p in g["P"]} if (pavg(L10, nm, "min") or 0) >= 22 and nm not in out | left}
        s["sat"] = [ko(nm) for nm in main if nm not in Y["P"]]; s["low"] = [[ko(nm), Y["P"][nm]["min"], r1(pavg(L[:-1], nm, "min"))] for nm in main if nm in Y["P"] and pavg(L[:-1], nm, "min") and Y["P"][nm]["min"] <= pavg(L[:-1], nm, "min") - 5]
        s["high"] = [[ko(nm), Y["P"][nm]["min"], r1(pavg(L[:-1], nm, "min"))] for nm in main if nm in Y["P"] and pavg(L[:-1], nm, "min") and Y["P"][nm]["min"] >= pavg(L[:-1], nm, "min") + 4]; s["ym"] = Y["m"]; s["yo"] = Y["o"]
    X["sch"] = s
    k = 0
    for g in reversed(L):
        if g["home"] != L[-1]["home"]: break
        k += 1
    X["trip"] = dict(home=L[-1]["home"], n=k)
    # 8) 접전, 3점 기복, 핸디·언오버
    c = [g for g in L if abs(g["m"]) <= 5]; cl = [AGG[str(g["d"].get("eid"))]["teams"][t] for g in L if t in ((AGG.get(str(g["d"].get("eid"))) or {}).get("teams") or {})]; cl = [x for x in cl if x.get("cl")]
    X["close"] = dict(rec=rec(c), cl=r1(av([x["cl_pts"] - x["cl_opp"] for x in cl])) if cl else None, cln=len(cl))
    X["luck"] = dict(tp5=pc(tsum(L5, "tpm"), tsum(L5, "tpa")), tp=pc(tsum(L, "tpm"), tsum(L, "tpa")), otp5=pc(tsum(L5, "tpm", "op"), tsum(L5, "tpa", "op")), otp=pc(tsum(L, "tpm", "op"), tsum(L, "tpa", "op")))
    X["bet"] = dict(ats=ats(L), ats10=ats(L10), ats_ha=ats([g for g in L if g["home"] == oL["home_t"]]), ou=ovr(L), ou10=ovr(L10))
    # 9) 맞대결: 빠졌던 주전
    H = []
    for g in L:
        if g["o"] != o: continue
        reg = lambda tt, PP: [ko(nm) for nm in {p for q in games(tt, g["d"]["start"])[-10:] for p in q["P"]} if (pavg(games(tt, g["d"]["start"])[-10:], nm, "min") or 0) >= 26 and nm not in PP]
        H.append(dict(d=g["day"].strftime("%m/%d"), ha="홈" if g["home"] else "원정", sc=f"{g['d']['score'][t]}-{g['d']['score'][o]}", tp=f"{g['me']['tpm']}/{g['me']['tpa']} vs {g['op']['tpm']}/{g['op']['tpa']}", tov=f"{g['me']['tov']} vs {g['op']['tov']}", bench=f"{sum(p['pts'] for p in g['P'].values() if not p['starter'])} vs {sum(p['pts'] for p in g['OP'].values() if not p['starter'])}", miss=reg(t, g["P"]), omiss=reg(o, g["OP"])))
    X["h2h"] = H
    # 10) 오늘과 비슷한 라인업: 득점 12점 이상 결장 선수가 똑같이 빠졌던 경기
    key = [nm for nm in out if any(nm in g["P"] for g in L) and (pavg([g for g in L if nm in g["P"]], nm, "pts") or 0) >= 12]; S = L; used = []
    for nm in sorted(key, key=lambda nm: -pavg([g for g in L if nm in g["P"]], nm, "pts")):
        if next(i for i, g in enumerate(L) if nm in g["P"]) >= 5: continue   # 시즌 중 합류한 선수는 합류 전 경기를 "없던 경기"로 세지 않는다
        Z = [g for g in S if nm not in g["P"]]
        if len(Z) >= 3: S = Z; used.append(ko(nm))
    ha = [g for g in S if g["home"] == oL["home_t"]]
    X["sim"] = dict(miss=used, unk=[ko(nm) for nm in key if ko(nm) not in used], n=len(S), rec=rec(S), ats=ats(S), pf=r1(av([g["d"]["score"][t] for g in S])), pa=r1(av([g["d"]["score"][g["o"]] for g in S])), ha=rec(ha), ha_pf=r1(av([g["d"]["score"][t] for g in ha])), ha_pa=r1(av([g["d"]["score"][g["o"]] for g in ha]))) if key else None
    hf = [g for g in L if g["home"] == oL["home_t"] and g["sp"] is not None]
    X["role"] = dict(fav=dict(rec=rec([g for g in hf if g["sp"] < 0]), ats=ats([g for g in hf if g["sp"] < 0])), dog=dict(rec=rec([g for g in hf if g["sp"] > 0]), ats=ats([g for g in hf if g["sp"] > 0])))
    X["txt"] = lines(X, oL["home_t"], o)
    return X

def lines(X, home, o):   # 화면·글에 쓰는 쉬운 문장
    J = lambda w, a, b: w + (a if (ord(w[-1]) - 0xAC00) % 28 else b) if w and "가" <= w[-1] <= "힣" else w + b
    sg = lambda x: ("+" if x > 0 else "") + str(x); rr = lambda r: f"{r['w']}승 {r['l']}패(득실 {sg(r['m'])})"; aa = lambda a: f"핸디 {a['w']}/{a['n']}"; T_ = []; hw = "홈" if home else "원정"
    for q in X["who"]:
        t = f"{q['n']} {q['st']} · 평균 {q['pts']}점 {q['min']}분. 뛸 때 {rr(q['on'])}" + (f", 없을 때 {rr(q['off'])}" if q["off"] else ", 빠진 경기가 없어 없을 때는 기록으로 모름")
        if q.get("up"): t += ". 없을 때 " + ", ".join(f"{u[0]} {u[3]}→{u[4]}점" for u in q["up"][:2] if u[4] > u[3])
        T_.append(["나오면/안 나오면" if "결장" not in q["st"] else "결장", t.rstrip(". 없을 때 ") if t.endswith("없을 때 ") else t])
    s = X.get("sim")
    if s and s["miss"]: T_.append(["비슷한 라인업", f"{'·'.join(s['miss'])} 없이 {s['n']}경기 {rr(s['rec'])}" + (f", 합계 평균 {s['pf'] + s['pa']:.0f}점" if s.get("pf") and s.get("pa") else "") + (f", 그중 {hw} {rr(s['ha'])}" if s["ha"] else "") + (f". {'·'.join(s['unk'])}까지 같이 빠진 경기는 거의 없음" if s["unk"] else "")])
    b = X["bench"]; T_.append(["벤치", f"경기당 {b['pts']}점({b['rk']}위), 벤치가 뛸 때 48분당 득실 {sg(b['net'])}({b['net_rk']}위) · 주전 {sg(b['snet'])}({b['snet_rk']}위). 오늘 쓸 벤치 " + ", ".join(f"{x[0]} {x[2]}점{'(불투명)' if x[3] else ''}" for x in b["today"][:4]) + f" · 합 {b['today_pts']}점"])
    f = X["ft"]; T_.append(["파울·자유투", f"파울 {f['pf']}개(많은 순 {f['pf_rk']}위), 자유투 얻음 {f['fta']}개({f['fta_rk']}위) · 내줌 {f['ofta']}개({f['ofta_rk']}위), 성공률 {f['ftp']}%({f['ftp_rk']}위)" + (". 파울 많은 선수 " + ", ".join(f"{x[0]}(5파울 이상 {x[2]}번)" for x in f["big"] if x[2] >= 3) if any(x[2] >= 3 for x in f["big"]) else "")])
    m = X["form"]; T_.append(["이길 경기 이겼나", " · ".join(f"{nm} {rr(m[k])}" for k, nm in (("fav", "정배일 때"), ("dog", "역배일 때"), ("strong", "승률 6할 이상 상대"), ("weak", "4할 이하 상대")) if m[k]) + f". 최근 10경기 상대 수준까지 보면 득실 {sg(m['adj10'])}"])
    r = X["role"]["fav" if (X["role"]["fav"]["ats"] or {}).get("n", 0) else "dog"]
    T_.append(["핸디 성적", " · ".join(f"{hw} {nm} {rr(X['role'][k]['rec'])} {aa(X['role'][k]['ats'])}" for k, nm in (("fav", "정배"), ("dog", "역배")) if X["role"][k]["ats"]) + (f" · 최근 10경기 {aa(X['bet']['ats10'])}" if X["bet"]["ats10"] else "")])
    if X["type"]: T_.append(["까다로운 유형", " · ".join(f"{q['k']} 상대 {rr(q)} {aa(q['ats'])}" if q["ats"] else f"{q['k']} 상대 {rr(q)}" for q in X["type"][:4])])
    for j in X["join"]:
        t = f"{j['n']} 합류({j['since']}) 뒤 {rr(j['rec'])}, 그 전 15경기 {rr(j['before'])}"
        if j["ch"]: t += ". " + ", ".join(f"{c[0]} {c[1]}→{c[2]}점" for c in j["ch"][:3])
        T_.append(["조합 변화", t])
    if X["hot"]: T_.append(["최근 5경기 변화", ", ".join(f"{h[0]} {h[1]}→{h[2]}점({h[3]}→{h[4]}분)" for h in X["hot"][:3])])
    c = X["sch"]; t = f"휴식 {c['rest']}일" if not c["b2b"] else "오늘 백투백"
    if c.get("kind"):
        q = (c.get("kinds") or {}).get(c["kind"]); t += f"({c['kind']})" + (f" · 같은 {c['kind']} 백투백 {rr(q['rec'])}" + (f" {aa(q['ats'])}" if q["ats"] else "") if q else f" · {c['kind']} 백투백은 이번 시즌 처음")
    if c["rec"]: t += f" · 이번 시즌 백투백 전체 {rr(c['rec'])}" + (f" {aa(c['ats'])}" if c["ats"] else "")
    if c.get("sat"): t += f" · 직전 경기 쉰 주전 {', '.join(c['sat'])}"
    if c.get("low"): t += " · 직전 출전시간 줄여 준 선수 " + ", ".join(f"{x[0]} {x[1]}분" for x in c["low"][:3])
    if c.get("high"): t += " · 직전에 많이 뛴 선수 " + ", ".join(f"{x[0]} {x[1]}분(평소 {x[2]})" for x in sorted(c["high"], key=lambda x: -x[1])[:3])
    T_.append(["일정", t])
    l = X["luck"]; k = X["close"]; T_.append(["접전·3점 기복", (f"5점 차 이내 {k['rec']['w']}승 {k['rec']['l']}패 · " if k["rec"] else "") + f"3점 최근 5경기 {l['tp5']}%(시즌 {l['tp']}%), 상대 3점 {l['otp5']}%(시즌 {l['otp']}%)"])
    for h in X["h2h"]: T_.append(["맞대결", f"{h['d']} {h['ha']} {h['sc']} · 3점 {h['tp']} · 벤치 {h['bench']}" + (f" · 우리 결장 {', '.join(h['miss'])}" if h["miss"] else "") + (f" · 상대 결장 {', '.join(h['omiss'])}" if h["omiss"] else "")])
    if X["ex"]: T_.append(["친정팀", f"{', '.join(X['ex'])} 이전 팀 상대"])
    return T_

def run(day):
    fn = os.path.join(DATA, day + ".json"); D = load(fn)
    if not D or not D.get("nba"): return
    LG = {}
    for g in D["nba"]:
        b = g["start"][:13]
        if b not in LG: LG[b] = league(g["start"])
        T, RK = LG[b]; a, h = g["a"]["k"], g["h"]["k"]
        try:
            pr = lambda x: (x.get("proj") or {}).get("st") or []; mn = lambda x: (x.get("proj") or {}).get("mnp") or []
            gn = lambda x: [y.get("n") if isinstance(y, dict) else (y[0] if isinstance(y, list) else y) for y in ((x.get("moves") or {}).get("gone") or [])]
            g["deep"] = dict(a=side(a, h, g["a"].get("ply") or [], pr(g["a"]), mn(g["a"]), gn(g["a"]), g["start"], T, RK, dict(home_t=False)), h=side(h, a, g["h"].get("ply") or [], pr(g["h"]), mn(g["h"]), gn(g["h"]), g["start"], T, RK, dict(home_t=True)))
        except Exception as e: print("세부 점검 실패", g["id"], repr(e))
    save(fn, D, compact=True); print("deepcheck", day, sum(1 for g in D["nba"] if g.get("deep")), "경기")
if __name__ == "__main__":
    for d in sys.argv[1:]: run(d)
