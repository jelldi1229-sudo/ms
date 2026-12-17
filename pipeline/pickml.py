"""픽 모델 (경기 결과로 직접 학습) — 언오버
점수를 시뮬레이션하는 대신, "이 경기는 오버였나 언더였나"를 경기 전에 알 수 있는 정보로 직접 맞히도록 학습한다.
학습 데이터: 지난 시즌(2025-26) 전 경기 + 이번 시즌 끝난 경기 (ESPN 박스스코어, DraftKings 마감 라인).
특성(모두 그 경기 전까지의 기록만 사용):
  총점 라인, 팀 레이팅으로 계산한 예상 총점과 라인의 차이(시즌·최근 10경기·최근 5경기), 최근 페이스 변화,
  두 팀의 최근 10경기 라인 대비 총점, 백투백·휴식일, 결장 선수 출전시간 합, 3점 운(최근 vs 시즌),
  자유투 비율, 시즌 초반 여부, 핸디 크기
모델: 로지스틱 회귀(C=0.1). 검증: 월별로 그 전 경기만으로 학습해 다음 달을 맞히는 방식(처음 보는 경기만 채점).
핸디도 같은 방식으로 검증했지만 50%를 넘지 못해 픽에는 쓰지 않는다 (지금 핸디 픽 규칙 유지).
"""
import os, json, glob, collections, datetime as dt
import numpy as np
from common import BACK

_CACHE = {}
C_OU = 0.1

def _games():
    G = []
    prev = json.load(open(os.path.join(BACK, "prev_games.json"), encoding="utf-8"))
    for r in prev["rows"]:
        d, h, a, hp, ap, sp, tot, bh, ba, ph, pa = r[:11]
        G.append(dict(season="2025-26", date=d, h=h, a=a, hp=hp, ap=ap, sp=sp, tot=tot, box={h: bh, a: ba}, ply={h: dict(ph), a: dict(pa)}))
    for f in glob.glob(os.path.join(BACK, "docs", "*.json")):
        try: x = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        if x.get("status") != "closed": continue
        h, a = x["home"], x["away"]; sc = x.get("score") or {}
        if h not in sc or a not in sc: continue
        box, ply = {}, {}
        for t in (h, a):
            P = (x.get("ps") or {}).get(t) or []
            if not P: break
            s = lambda k: sum(int(p.get(k) or 0) for p in P)
            reb = s("reb"); orb = s("oreb")
            box[t] = [s("fga"), s("fgm"), s("tpa"), s("tpm"), s("fta"), s("ftm"), orb, reb - orb, s("tov")]
            ply[t] = {p["n"]: p.get("min") or 0 for p in P if p.get("played") and (p.get("min") or 0) > 0}
        if len(box) < 2: continue
        L = (x.get("lines") or {}).get("close") or {}
        try: d = (dt.datetime.strptime(x["start"], "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date().isoformat()
        except Exception: d = x["date"]
        G.append(dict(season="2026-27", date=d, h=h, a=a, hp=sc[h], ap=sc[a], sp=L.get("spread"), tot=L.get("total"), box=box, ply=ply))
    G.sort(key=lambda g: (g["date"], g["h"]))
    seen, out = set(), []
    for g in G:
        k = (g["date"], g["h"], g["a"])
        if k in seen: continue
        seen.add(k); out.append(g)
    return out

KS = ["pf", "pa", "poss", "fga", "fgm", "tpa", "tpm", "fta", "tov", "orb", "opp_drb", "o_fga", "o_fgm", "o_tpa", "o_tpm", "o_fta", "o_tov"]
def _rate(L):
    if not L: return None
    S = {k: sum(x[k] for x in L) for k in KS}; P = S["poss"]
    return dict(ortg=100 * S["pf"] / P, drtg=100 * S["pa"] / P, pace=P / len(L), tp=S["tpm"] / max(1, S["tpa"]), o_tp=S["o_tpm"] / max(1, S["o_tpa"]),
                ftr=S["fta"] / S["fga"], o_ftr=S["o_fta"] / S["o_fga"])

class _State:
    def __init__(self):
        self.log = collections.defaultdict(list); self.pmin = collections.defaultdict(list); self.last = {}
    def team(self, t, season, date, played_names):
        L = [x for x in self.log[t] if x["season"] == season]
        if len(L) < 5: return None
        R, R10, R5 = _rate(L), _rate(L[-10:]), _rate(L[-5:])
        ou = [x["oum"] for x in L[-10:] if x["oum"] is not None]
        pd = self.last.get(t); d = dt.date.fromisoformat(date)
        H = self.pmin[t][-10:]; avg = collections.defaultdict(list)
        for gm in H:
            for n, m in gm.items():
                if m > 0: avg[n].append(m)
        miss = sum(np.mean(v) * len(v) / len(H) for n, v in avg.items() if len(v) >= 3 and n not in played_names(avg))
        return dict(R=R, R10=R10, R5=R5, ou10=float(np.mean(ou)) if ou else 0.0, n=len(L),
                    rest=min(4, (d - pd).days - 1) if pd else 3, b2b=int(pd is not None and (d - pd).days == 1), miss=float(miss))
    def add(self, g):
        bh, ba = g["box"][g["h"]], g["box"][g["a"]]
        poss = ((bh[0] - bh[6] + bh[8] + 0.44 * bh[4]) + (ba[0] - ba[6] + ba[8] + 0.44 * ba[4])) / 2
        for t, me, op, pf, pa, home in ((g["h"], bh, ba, g["hp"], g["ap"], True), (g["a"], ba, bh, g["ap"], g["hp"], False)):
            oum = None if g["tot"] is None else g["hp"] + g["ap"] - g["tot"]
            self.log[t].append(dict(season=g["season"], pf=pf, pa=pa, poss=poss, fga=me[0], fgm=me[1], tpa=me[2], tpm=me[3], fta=me[4], tov=me[8], orb=me[6], opp_drb=op[7],
                                    o_fga=op[0], o_fgm=op[1], o_tpa=op[2], o_tpm=op[3], o_fta=op[4], o_tov=op[8], oum=oum))
            self.pmin[t].append(dict(g["ply"].get(t) or {})); self.last[t] = dt.date.fromisoformat(g["date"])

NAMES = ["tot", "gap", "gap10", "gap5", "pacechg", "ouh", "oua", "b2b", "rest", "miss", "tpluck", "ftr", "early", "absp"]
def _feat(H, A, tot, sp):
    def pt(s, pc): return pc * ((H[s]["ortg"] + A[s]["drtg"]) + (A[s]["ortg"] + H[s]["drtg"])) / 200
    pace = (H["R"]["pace"] + A["R"]["pace"]) / 2; p10 = (H["R10"]["pace"] + A["R10"]["pace"]) / 2; p5 = (H["R5"]["pace"] + A["R5"]["pace"]) / 2
    luck = sum(X["R10"][k] - X["R"][k] for X in (H, A) for k in ("tp", "o_tp"))
    return [tot, pt("R", pace) - tot, pt("R10", p10) - tot, pt("R5", p5) - tot, p10 - pace, H["ou10"], A["ou10"], H["b2b"] + A["b2b"], H["rest"] + A["rest"],
            H["miss"] + A["miss"], luck, H["R"]["ftr"] + A["R"]["ftr"] + H["R"]["o_ftr"] + A["R"]["o_ftr"], min(H["n"], A["n"]), abs(sp or 0)]

def _fit(X, y):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    m = make_pipeline(StandardScaler(), LogisticRegression(C=C_OU, max_iter=2000)); m.fit(X, y); return m

def _train():
    if "m" in _CACHE: return _CACHE
    G = _games(); st = _State(); X, y, D, S = [], [], [], []
    for g in G:
        H = st.team(g["h"], g["season"], g["date"], lambda pool, t=g["h"]: set(g["ply"].get(t) or {}))
        A = st.team(g["a"], g["season"], g["date"], lambda pool, t=g["a"]: set(g["ply"].get(t) or {}))
        if H and A and g["tot"] is not None and g["hp"] + g["ap"] != g["tot"]:
            X.append(_feat(H, A, g["tot"], g["sp"])); y.append(int(g["hp"] + g["ap"] > g["tot"])); D.append(g["date"]); S.append(g["season"])
        st.add(g)
    X, y, D = np.array(X), np.array(y), np.array(D)
    # 월별 전진 검증 (처음 보는 경기만 채점)
    mon = np.array([d[:7] for d in D]); P = np.full(len(y), np.nan)
    for m in sorted(set(mon)):
        tr = mon < m; te = mon == m
        if tr.sum() < 200: continue
        P[te] = _fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    ok = ~np.isnan(P); hit = (P[ok] > 0.5) == (y[ok] == 1); conf = np.abs(P[ok] - 0.5); thr = float(np.quantile(conf, 0.7)) if ok.any() else 0.05
    seas = np.array(S)[ok]; top = conf >= thr
    rec = lambda mk: dict(w=int(hit[mk].sum()), n=int(mk.sum()))
    _CACHE.update(m=_fit(X, y), st=st, thr=thr, n_train=int(len(y)),
                  wf=dict(all=rec(np.ones_like(hit, bool)), prev=rec(seas == "2025-26"), cur=rec(seas == "2026-27"), top=rec(top), top_cur=rec(top & (seas == "2026-27")), thr=round(thr, 3)))
    return _CACHE

def predict_ou(home, away, date_et, tv, hv, outs_h=(), outs_a=()):
    """오버 확률과 정보. 계산할 수 없으면 None."""
    try:
        c = _train(); st = c["st"]
        season = "2026-27"
        H = st.team(home, season, date_et, lambda pool: set(pool) - set(outs_h))
        A = st.team(away, season, date_et, lambda pool: set(pool) - set(outs_a))
        if not H or not A or tv is None: return None
        x = np.array([_feat(H, A, tv, hv)]); p = float(c["m"].predict_proba(x)[0, 1])
        f = dict(zip(NAMES, x[0].tolist()))
        return dict(p=round(p, 3), top=abs(p - 0.5) >= c["thr"], gap=round(f["gap"], 1), miss=round(f["miss"], 1), n=c["n_train"])
    except Exception as e:
        print("pickml 실패:", repr(e)); return None

def report():
    try: return _train()["wf"]
    except Exception as e: print("pickml report 실패:", repr(e)); return None

if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False))
