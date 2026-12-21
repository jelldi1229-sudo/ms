"""종합 픽 모델 (12/10~): 라인업·홈원정·연승연패·휴식/백투백·상성·결장·기복을 모두 넣어 핸디(홈 커버)와 언오버(오버)를 직접 맞힌다.
학습: 지난 시즌(2025-26) 전 경기 + 이번 시즌 끝난 경기. 경기 전 정보만 사용(그 경기 전까지의 기록).
특성 (팀마다 계산, 홈−원정 또는 각각):
  라인업: 결장자 뺀 오늘 로테이션과 출전시간 구성이 비슷했던 경기를 가중한 상대 보정 공격·수비·페이스 → 예상 마진/총점과 라인의 차이
  시즌 전체 기준 예상과 라인의 차이, 홈(원정) 경기 득실 마진, 휴식일·백투백·4일 3경기, 연승·연패, 최근 5경기 승률,
  최근 10경기 핸디 커버 마진·총점 대비, 평소 15분+ 선수 결장 출전시간, 팀 기복(경기별 마진 흔들림), 공격 vs 상대 수비 상성, 페이스 차이
모델: 로지스틱 회귀 C=0.1. 검증: 월별로 그 전 경기만으로 학습해 다음 달을 맞힘 (2시즌 804경기: 핸디 52.2%, 언오버 51.5%).
"""
import os, json, glob, math, collections, datetime as dt
import numpy as np
from common import BACK

_C = {}
C = 0.1

def _games():
    G = {}
    prev = json.load(open(os.path.join(BACK, "prev_games.json"), encoding="utf-8"))
    for r in prev["rows"]:
        d, h, a, hp, ap, sp, tot, bh, ba, ph, pa = r[:11]; ex = r[11] if len(r) > 11 else {}
        po = lambda b: b[0] + 0.44 * b[4] - b[6] + b[8]
        bx = lambda b, x: dict(fga=b[0], fgm=b[1], tpa=b[2], tpm=b[3], fta=b[4], tov=b[8], ast=(x or [0, 0, 0])[0], paint=(x or [0, 0, 0])[1], fb=(x or [0, 0, 0])[2])
        G[(d, h, a)] = dict(s="prev", d=d, h=h, a=a, hp=hp, ap=ap, poss=(po(bh) + po(ba)) / 2, sp=sp, tot=tot, ph={n: m for n, m in ph}, pa={n: m for n, m in pa},
                            bh=bx(bh, ex.get("xh")), ba=bx(ba, ex.get("xa")))
    for f in glob.glob(os.path.join(BACK, "docs", "*.json")):
        try: x = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        if x.get("status") != "closed": continue
        h, a = x["home"], x["away"]; ts = x.get("ts") or {}
        try:
            d = (dt.datetime.strptime(x["start"], "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date().isoformat()
            po = lambda t: ts[t]["fga"] + 0.44 * ts[t]["fta"] - ts[t]["oreb"] + ts[t]["tov"]; poss = (po(h) + po(a)) / 2
        except Exception: continue
        L = (x.get("lines") or {}).get("close") or {}
        P = lambda t: {p["n"]: p.get("min") or 0 for p in (x.get("ps") or {}).get(t, []) if p.get("played") and p.get("min")}
        B = lambda t: {k: ts[t].get(k, 0) or 0 for k in ("fga", "fgm", "tpa", "tpm", "fta", "tov", "ast", "paint", "fb")}
        G[(d, h, a)] = dict(s="cur", d=d, h=h, a=a, hp=x["score"][h], ap=x["score"][a], poss=poss, sp=L.get("spread"), tot=L.get("total"), ph=P(h), pa=P(a), bh=B(h), ba=B(a))
    return sorted(G.values(), key=lambda g: (g["d"], g["h"]))

def _ratings(L):
    P = sum(g["poss"] for g in L); return 100 * sum(g["pf"] for g in L) / P, 100 * sum(g["pa"] for g in L) / P

def _vsplit(A, H, home):   # 홈팀은 홈 경기, 원정팀은 원정 경기만 본 공격·수비 (최근 15경기, 표본 적으면 전체 쪽으로 당김)
    V = [a for a, x in zip(A, H) if x["home"] == home][-15:]; B = A[-15:]; k = len(V); w = k / (k + 5)
    f = lambda L, i: float(np.mean([a[i] for a in L])) if L else 0.0
    return dict(vo=w * f(V, 0) + (1 - w) * f(B, 0), vd=w * f(V, 1) + (1 - w) * f(B, 1))

class Engine:
    def __init__(self):
        self.H = collections.defaultdict(list); self.tot = collections.defaultdict(lambda: [0.0, 0.0, 0.0])   # season -> pf, pa, poss
        self.SR = collections.defaultdict(dict)
    def LG(self, s):
        t = self.tot[s]; return 100 * t[0] / t[2] if t[2] else 114.0
    def team(self, s, T, date, avail, home):
        H = self.H[(s, T)]
        if len(H) < 8: return None
        LG = self.LG(s); SR = self.SR[s]
        def adj(x):
            o = SR.get(x["opp"], (LG, LG)); return x["pf"] / x["poss"] * 100 - (o[1] - LG), x["pa"] / x["poss"] * 100 - (o[0] - LG)
        A = [adj(x) for x in H]
        pl = collections.defaultdict(list)
        for x in H[-15:]:
            for n, mn in x["pl"].items(): pl[n].append(mn)
        exp = {n: (float(np.mean(pl[n][-10:])) if pl.get(n) else 12.0) for n in avail}
        sc = 240 / sum(exp.values()) if exp else 1; exp = {n: m * sc for n, m in exp.items()}
        W = []
        for i, x in enumerate(H):
            D = sum(abs(exp.get(n, 0) - x["pl"].get(n, 0)) for n in set(exp) | set(x["pl"])) / 240
            W.append(math.exp(-D / 0.3) * 0.98 ** (len(H) - 1 - i))
        W = np.array(W); W = W / W.sum()
        offM = float(np.dot(W, [a[0] for a in A])); defM = float(np.dot(W, [a[1] for a in A]))
        d0 = dt.date.fromisoformat(date); last = dt.date.fromisoformat(H[-1]["d"]); rest = (d0 - last).days - 1
        st = 0
        for x in reversed(H):
            w = x["pf"] > x["pa"]
            if st == 0: st = 1 if w else -1
            elif (st > 0) == w: st += 1 if w else -1
            else: break
        ats = [x["cov"] for x in H[-10:] if x["cov"] is not None]; ou = [x["oum"] for x in H[-10:] if x["oum"] is not None]
        ven = [a[0] - a[1] for a, x in zip(A, H) if x["home"] == home]
        L = H[-20:]; P_ = sum(x["poss"] for x in L)
        sm = lambda who, k: sum(x[who][k] for x in L)
        sty = dict(tpar=sm("me", "tpa") / max(1, sm("me", "fga")), tp=sm("me", "tpm") / max(1, sm("me", "tpa")), o_tpar=sm("op", "tpa") / max(1, sm("op", "fga")), o_tp=sm("op", "tpm") / max(1, sm("op", "tpa")),
                   paint=100 * sm("me", "paint") / P_, o_paint=100 * sm("op", "paint") / P_, tovr=100 * sm("me", "tov") / P_, o_tovr=100 * sm("op", "tov") / P_,
                   astr=sm("me", "ast") / max(1, sm("me", "fgm")), pts3=3 * sm("me", "tpm") / max(1, sum(x["pf"] for x in L)), ptsp=sm("me", "paint") / max(1, sum(x["pf"] for x in L)))
        last = H[-1]
        return dict(sty=sty, last=dict(opp=last["opp"], pf=last["pf"], pa=last["pa"], home=last["home"], d=last["d"]), offM=offM, defM=defM, offS=float(np.mean([a[0] for a in A])), defS=float(np.mean([a[1] for a in A])),
                    paceM=float(np.dot(W, [x["poss"] for x in H])), paceS=float(np.mean([x["poss"] for x in H])),
                    sdM=float(np.sqrt(np.dot(W, [((a[0] - a[1]) - (offM - defM)) ** 2 for a in A]))),
                    miss=float(sum(np.mean(v) for n, v in pl.items() if n not in avail and len(v) >= 5 and np.mean(v) >= 15)),
                    rest=min(rest, 4), b2b=int(rest == 0), g3=int(sum(1 for x in H[-3:] if (d0 - dt.date.fromisoformat(x["d"])).days <= 3) >= 2),
                    streak=st, l5=sum(x["pf"] > x["pa"] for x in H[-5:]) / min(5, len(H)), ats10=float(np.mean(ats)) if ats else 0.0, ou10=float(np.mean(ou)) if ou else 0.0,
                    venue=float(np.mean(ven)) if len(ven) >= 3 else float(np.mean([a[0] - a[1] for a in A])), prevhome=int(H[-1]["home"]), **_vsplit(A, H, home))
    def add(self, g):
        s = g["s"]
        for T, O, pf, pa, pl, home in ((g["h"], g["a"], g["hp"], g["ap"], g["ph"], True), (g["a"], g["h"], g["ap"], g["hp"], g["pa"], False)):
            cov = None if g["sp"] is None else (pf - pa) + (g["sp"] if home else -g["sp"]); oum = None if g["tot"] is None else g["hp"] + g["ap"] - g["tot"]
            me, op = (g["bh"], g["ba"]) if home else (g["ba"], g["bh"])
            self.H[(s, T)].append(dict(opp=O, pf=pf, pa=pa, poss=g["poss"], pl=pl, d=g["d"], home=home, cov=cov, oum=oum, me=me, op=op))
        t = self.tot[s]; t[0] += g["hp"] + g["ap"]; t[1] += g["hp"] + g["ap"]; t[2] += 2 * g["poss"]
        for T in (g["h"], g["a"]): self.SR[s][T] = _ratings(self.H[(s, T)])

def _mt(H, A, LG, k):
    pc = (H["pace" + k] + A["pace" + k]) / 2
    ph = (H["off" + k] + A["def" + k] - LG + 1) * pc / 100; pa = (A["off" + k] + H["def" + k] - LG - 1) * pc / 100
    return ph - pa, ph + pa, pc

# 12/21 구조 특징(아르마다식 포지션 분석): 오늘 선발 기준 1번 조율(가드 선발 최다 어시스트) · 앞선(가드 상위 2명 득점+1.5×어시) · 골밑(포워드·센터 상위 3명 득점+1.2×리바)
#   · 최고 선수 · 선발 득점 합 — 선수 기록은 이번 시즌 리그 전체(이적 전 팀 포함) 최근 15경기. 홈−원정.
#   검증(월별 재학습 860경기, 편한 일정 규칙 후): 53.8% → 54.3% (지난 53.7 → 53.7, 이번 54.2 → 55.6).
_SF = {}
def _struct_all():
    """경기 키(ET 날짜|홈|원정) → 구조 특징 5개. 지난 시즌은 미리 계산한 파일, 이번 시즌은 docs로 계산. 선수 기록 기록(_SF['pl'])도 같이 만든다."""
    if _SF: return _SF
    try: F = json.load(open(os.path.join(BACK, "struct_prev.json"), encoding="utf-8"))
    except Exception: F = {}
    docs = []
    for f in glob.glob(os.path.join(BACK, "docs", "*.json")):
        try: x = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        if x.get("status") == "closed" and isinstance(x.get("ps"), dict): docs.append(x)
    docs.sort(key=lambda x: x["start"]); pl = collections.defaultdict(list)
    for x in docs:
        try: d = (dt.datetime.strptime(x["start"], "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date().isoformat()
        except Exception: continue
        st = {t: [(p["n"], (p.get("pos") or "")[:1]) for p in x["ps"].get(t, []) if p.get("starter") and p.get("played")] for t in (x["home"], x["away"])}
        v = _struct_diff(st[x["home"]], st[x["away"]], pl)
        if v: F[f'{d}|{x["home"]}|{x["away"]}'] = v
        for t in (x["home"], x["away"]):
            for p in x["ps"].get(t, []):
                if p.get("played") and p.get("min"): pl[p["n"]].append((p.get("pts") or 0, p.get("ast") or 0, p.get("reb") or 0, (p.get("pos") or "")[:1]))
    _SF.update(F=F, pl=pl); return _SF
def _struct_side(st, pl):
    av = lambda L, k: sum(x[k] for x in L[-15:]) / len(L[-15:])
    q = [(pos or (pl[n][-1][3] if pl.get(n) else ""), pl[n]) for n, pos in st if len(pl.get(n, [])) >= 3]
    if len(q) < 4: return None
    gs = [L for pos, L in q if pos == "G"]; fs = [L for pos, L in q if pos in ("F", "C")]
    return [max([av(L, 1) for L in gs], default=0), sum(sorted([av(L, 0) + 1.5 * av(L, 1) for L in gs], reverse=True)[:2]),
            sum(sorted([av(L, 0) + 1.2 * av(L, 2) for L in fs], reverse=True)[:3]), max(av(L, 0) + 1.5 * av(L, 1) + 1.2 * av(L, 2) for _, L in q), sum(av(L, 0) for _, L in q)]
def _struct_diff(sth, sta, pl):
    h, a = _struct_side(sth, pl), _struct_side(sta, pl)
    return [round(h[i] - a[i], 3) for i in range(5)] if h and a else None
AH_NAMES = ["핸디", "라인업 기준 예상−라인", "시즌 기준 예상−라인", "홈/원정 성적 차", "휴식일 차", "홈 백투백", "원정 백투백", "홈 4일3경기", "원정 4일3경기", "홈 연승연패", "원정 연승연패",
            "최근5 승률 차", "홈 최근 커버", "원정 최근 커버", "홈 결장", "원정 결장", "기복 합", "홈 공격 상성", "원정 공격 상성", "페이스 차", "페인트존 상성",
            "1번 조율 차", "앞선 차", "골밑 차", "최고 선수 차", "선발 득점 차"]
# 근거 그림 (추천 판단용). 그림 안 근거를 합쳐서 픽 쪽(+)이면 받침, 반대(−)면 반대 그림.
# 추천 (12/17 업그레이드): 받침 그림 5개 이상, 또는 받침 4개 이상 + 받침 무게가 반대 무게의 2배 이상.
# 검증(처음 보는 2시즌 845경기): 추천 196경기 58.7%(지난 57.6%, 이번 62.2%) · 추천 아님 649경기 50.1%.
# 12/18: 핸디에 페인트존 득점 상성 추가(검증 858경기 52.2% → 52.7%, 추천 199경기 59.8%), 언오버에 3점 상성 추가(51.4% → 51.9%). 속공·턴오버·어시스트·다음 날 백투백은 떨어져서 안 넣음.
# 역배: 추천 + 핸디 픽이 플핸(언더독) + 핸디 3점 이하면 언더독 일반승 → 검증 29경기 17승(59%), 평균 배당 2.12, 수익률 +22%(지난 시즌 +18%, 이번 시즌 +39%). 모델 승리 확률로 직접 고르는 방식은 −16~−25%라 안 씀.
# 12/18 2차: 유튜브 분석가가 맞힌 방식 반영 — ① 편한 일정(홈팀이 직전 경기 홈 + 2일 이상 휴식)이면 핸디 홈: 858경기 52.7% → 54.0%(두 시즌 모두 상승)
#   ② 언오버에 홈팀 홈 공격 + 원정팀 원정 수비 추가: 51.9% → 52.9%. 홈·원정 따로 본 예상 점수차, 3점 의존도 경고는 떨어져서 안 넣음.
# 이전 기준(받침 5개 이상만) 119경기 58.8%. MSF식(그림 안 근거 하나라도 받치면 셈)·5그림·7그림 나누기는 더 낮아서 안 씀.
GROUPS = {"라인업": [1, 2, 14, 15], "상성": [17, 18, 19, 20], "흐름": [9, 10, 11, 12, 13], "일정": [4, 5, 6, 7, 8], "홈원정": [3], "기복": [16]}
REC_MIN = 5
REC_W = 2.0
def _fa(H, A, LG, sp):
    mM, tM, pM = _mt(H, A, LG, "M"); mS, tS, _ = _mt(H, A, LG, "S")
    return [sp, mM + sp, mS + sp, H["venue"] - A["venue"], H["rest"] - A["rest"], H["b2b"], A["b2b"], H["g3"], A["g3"], H["streak"], A["streak"], H["l5"] - A["l5"],
            H["ats10"], A["ats10"], H["miss"], A["miss"], H["sdM"] + A["sdM"], H["offM"] + A["defM"] - LG, A["offM"] + H["defM"] - LG, H["paceM"] - A["paceM"],
            (H["sty"]["paint"] + A["sty"]["o_paint"]) - (A["sty"]["paint"] + H["sty"]["o_paint"])]
def _fo(H, A, LG, sp, tot):
    mM, tM, pM = _mt(H, A, LG, "M"); mS, tS, _ = _mt(H, A, LG, "S")
    h3 = lambda X, Y: X["sty"]["tpar"] * X["sty"]["tp"] + Y["sty"]["o_tpar"] * Y["sty"]["o_tp"]
    return [tot, tM - tot, tS - tot, pM, H["b2b"] + A["b2b"], H["rest"] + A["rest"], H["ou10"], A["ou10"], H["miss"] + A["miss"], H["sdM"] + A["sdM"], H["streak"] + A["streak"], abs(sp or 0),
            h3(H, A) + h3(A, H), H["vo"] + A["vd"] - 2 * LG]

_LS = {}
def _last_starters(T):
    if not _LS:
        for f in glob.glob(os.path.join(BACK, "docs", "*.json")):
            try: x = json.load(open(f, encoding="utf-8"))
            except Exception: continue
            if x.get("status") != "closed" or not isinstance(x.get("ps"), dict): continue
            for t in (x["home"], x["away"]):
                if t not in _LS or x["start"] > _LS[t][0]: _LS[t] = (x["start"], [(p["n"], (p.get("pos") or "")[:1]) for p in x["ps"].get(t, []) if p.get("starter") and p.get("played")])
    return (_LS.get(T) or ("", []))[1]
# 12/21 언오버: 연승합(10)·엔진 총점 차(1)를 모델 입력에서 뺌 — 월별 재학습 887경기 53.1% → 54.2% (지난 53.2 → 54.3, 이번 52.8 → 54.2).
#   선발 득점·어시 합, 공격 리바운드, 턴오버, 자유투, 최근 5경기 총점 흐름은 넣어 봤지만 안 올라서 안 넣음. 엔진 총점 차는 언오버 골라 보기 근거로는 그대로 씀.
OU_IDX = [i for i in range(14) if i not in (1, 10)]
def _comfy(H):   # 편한 일정: 직전 경기가 홈이고 2일 이상 쉬고 다시 홈 (검증 156경기 홈 핸디 92승 59%)
    return int(H["rest"] >= 2 and H["prevhome"] == 1)

def _fit(X, y):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    m = make_pipeline(StandardScaler(), LogisticRegression(C=C, max_iter=3000)); m.fit(X, y); return m

def _train():
    if _C: return _C
    E = Engine(); XA, XO, ya, yo, D, S, CF = [], [], [], [], [], [], []
    for g in _games():
        H = E.team(g["s"], g["h"], g["d"], set(g["ph"]), True); A = E.team(g["s"], g["a"], g["d"], set(g["pa"]), False)
        if H and A and g["sp"] is not None and g["tot"] is not None and len(E.SR[g["s"]]) >= 25:
            LG = E.LG(g["s"])
            XA.append(_fa(H, A, LG, g["sp"]) + (_struct_all()["F"].get(f'{g["d"]}|{g["h"]}|{g["a"]}') or [0.0] * 5)); XO.append(_fo(H, A, LG, g["sp"], g["tot"]))
            ya.append(g["hp"] - g["ap"] + g["sp"]); yo.append(g["hp"] + g["ap"] - g["tot"]); D.append(g["d"]); S.append(g["s"]); CF.append(_comfy(H))
        E.add(g)
    XA, XO, ya, yo, D, S, CF = map(np.array, (XA, XO, ya, yo, D, S, CF)); mon = np.array([d[:7] for d in D])
    rec = {}
    for nm, X, y in (("ah", XA, ya), ("ou", XO[:, OU_IDX], yo)):
        P = np.full(len(y), np.nan)
        for m in sorted(set(mon)):
            tr = (mon < m) & (y != 0); te = mon == m
            if tr.sum() < 250: continue
            P[te] = _fit(X[tr], (y[tr] > 0).astype(int)).predict_proba(X[te])[:, 1]
        ok = ~np.isnan(P) & (y != 0); h = (P > 0.5) == (y > 0)
        r = lambda mk: dict(w=int(h[mk].sum()), n=int(mk.sum()))
        rec[nm] = dict(all=r(ok), prev=r(ok & (S == "prev")), cur=r(ok & (S == "cur")))
        if nm == "ah":   # 편한 일정 규칙 적용 후 / 편한 일정 경기의 홈 핸디
            h2 = np.where(CF == 1, y > 0, h); r2 = lambda mk: dict(w=int(h2[mk].sum()), n=int(mk.sum()))
            rec["ah_rule"] = dict(all=r2(ok), prev=r2(ok & (S == "prev")), cur=r2(ok & (S == "cur")))
            cm = (CF == 1) & (y != 0); rec["comfy"] = dict(w=int((y[cm] > 0).sum()), n=int(cm.sum()))
        _C["m_" + nm] = _fit(X[y != 0], (y[y != 0] > 0).astype(int))
    _C.update(E=E, wf=rec, n=int(len(ya)))
    return _C

def predict(home, away, date_et, hv, tv, outs_h=(), outs_a=(), st_h=None, st_a=None):
    """홈 커버 확률·오버 확률과 근거. 계산 못 하면 None."""
    try:
        c = _train(); E = c["E"]; s = "cur"
        def avail(T, outs):
            pl = collections.Counter()
            for x in E.H[(s, T)][-15:]:
                for n in x["pl"]: pl[n] += 1
            last = E.H[(s, T)][-1]["pl"] if E.H[(s, T)] else {}
            return {n for n, k in pl.items() if (k >= 2 or n in last) and n not in set(outs)}
        H = E.team(s, home, date_et, avail(home, outs_h), True); A = E.team(s, away, date_et, avail(away, outs_a), False)
        if not H or not A or hv is None or tv is None: return None
        SF = _struct_all(); pl = SF["pl"]
        sth = st_h or _last_starters(home); sta = st_a or _last_starters(away)
        sth = [(n, p) for n, p in sth if n not in set(outs_h)]; sta = [(n, p) for n, p in sta if n not in set(outs_a)]
        xs = _struct_diff(sth, sta, pl) or [0.0] * 5
        LG = E.LG(s); xa = np.array([_fa(H, A, LG, hv) + xs]); xo = np.array([_fo(H, A, LG, hv, tv)])
        pa_ = float(c["m_ah"].predict_proba(xa)[0, 1]); po_ = float(c["m_ou"].predict_proba(xo[:, OU_IDX])[0, 1])
        # 근거: 표준화 값 × 계수 → 홈 커버 쪽(+)/원정 쪽(−) 기여 큰 순
        mdl = c["m_ah"]; z = mdl[0].transform(xa)[0] * mdl[-1].coef_[0]
        why = sorted([(AH_NAMES[i], round(float(z[i]), 3)) for i in range(len(z))], key=lambda t: -abs(t[1]))[:5]
        sd_ = 1 if pa_ >= 0.5 else -1
        sup = {k: round(float(sum(z[i] for i in v)) * sd_, 3) for k, v in GROUPS.items()}   # +면 픽 쪽을 받침
        nsup = sum(1 for v in sup.values() if v > 0)
        V = z * sd_; wp = float(V[V > 0].sum()); wc = float(-V[V < 0].sum())
        rec = nsup >= REC_MIN or (nsup >= 4 and wp >= REC_W * wc)
        mM, tM, _ = _mt(H, A, LG, "M")
        # 역배: 추천 + 핸디 픽이 플핸(언더독) + 핸디 3점 이하 → 언더독 일반승
        comfy = _comfy(H); tired = int(A["b2b"] == 1 and A["prevhome"] == 0)
        if comfy and sd_ == -1: rec = False   # 편한 일정 규칙으로 홈으로 바뀌면 모델 쪽 추천은 해당 없음
        dog_home = hv > 0; pick_dog = (sd_ == 1) == dog_home
        dog = bool(rec and pick_dog and 0 < abs(hv) < 3.5 and not (comfy and sd_ == -1))
        R = lambda X: {k: round(v, 3) for k, v in X["sty"].items()}
        return dict(vol=round(float(H["sdM"] + A["sdM"]), 2), comfy=comfy, tired=tired, prevhome=[H["prevhome"], A["prevhome"]], dog=dog, dog_side="home" if dog_home else "away", sty=[R(H), R(A)], last=[H["last"], A["last"]], p_ah=round(pa_, 3), p_ou=round(po_, 3), why=why, sup=sup, nsup=nsup, rec=bool(rec), wp=round(wp, 3), wc=round(wc, 3), con=[k for k, v in sup.items() if v < 0], lu_m=round(mM, 1), lu_t=round(tM + 2 * LG * (H["paceM"] + A["paceM"]) / 200, 1),
                    ou=dict(gap=round(float(xo[0][1]), 2), pace=round(float(xo[0][3]), 2), h3=round(float(xo[0][12]), 3), b2b=int(xo[0][4]), paint_h=round(float(H["sty"]["paint"]), 2), miss_a=round(float(A["miss"]), 1)),   # 언오버 골라 보기용
                    f=dict(rest=[H["rest"], A["rest"]], b2b=[H["b2b"], A["b2b"]], streak=[H["streak"], A["streak"]], venue=[round(H["venue"], 1), round(A["venue"], 1)],
                           miss=[round(H["miss"]), round(A["miss"])], l5=[H["l5"], A["l5"]]))
    except Exception as e:
        print("pickall 실패:", home, away, repr(e)); return None

def report():
    try: c = _train(); return dict(c["wf"], n=c["n"])
    except Exception as e: print("pickall report 실패:", repr(e)); return None

if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False))
