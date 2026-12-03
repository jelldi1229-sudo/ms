"""쿼터별 예측 합성 — 시뮬 쿼터 분포에 '비슷한 경기 패턴'을 섞는다.
재료(쿼터 q = 1..4, 홈 기준 총점 t·마진 m):
  sim : 시뮬 쿼터 평균 (결장자·전력·피로·슈팅 상성 반영)
  lp  : 오늘 결장자가 똑같이 빠진 라인업 경기에서 두 팀의 쿼터 득점·실점 (표본 없으면 그 팀 시즌 전체)
  tm  : 두 팀의 시즌 전체 쿼터 득점·실점 (라인업 구분 없음 — 쿼터 습관)
  ln  : 핸디·언오버 기준점이 비슷한 리그 경기들의 쿼터 흐름 (기준점 차이는 1/4씩 보정)
  hh  : 이번 시즌 두 팀 맞대결의 쿼터 결과
합성: 예측 = sim + 절편(쿼터별) + Σ 가중치 × (재료 − sim). 가중치는 백테스트(172경기)로 학습하고,
      '시간 순서대로 미래를 보지 않고' 검증해 시뮬 단독보다 나을 때만 채택한다 (model/qblend.json).
CLI:  python3 pipeline/qblend.py fit      # 학습·검증·저장
      python3 pipeline/qblend.py report   # 저장된 결과 출력"""
import json, os, sys, glob
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, BACK, load, save

FEATS = ["lp", "tm", "ln", "hh"]
QB_PATH = os.path.join(MODEL, "qblend.json")
LN_K = 30            # 기준점이 가장 비슷한 경기 수
LN_SP, LN_TV = 1.0, 3.0   # 거리 정규화(핸디 1점, 총점 3점 = 같은 거리 1)


def load_docs():
    docs = [json.load(open(f)) for f in glob.glob(os.path.join(BACK, "docs/*.json"))]
    docs = [d for d in docs if d.get("periods") and len(d["periods"]) >= 4]
    return sorted(docs, key=lambda d: d["start"])


def qpts(d, t):
    return [d["periods"][str(q)].get(t, 0) for q in (1, 2, 3, 4)]


def played(d, t, name):
    return any(p["n"] == name and p.get("played") and (p.get("min") or 0) > 0 for p in (d.get("ps") or {}).get(t, []))


def avg(rows):
    return [float(np.mean([r[i] for r in rows])) for i in range(4)]


def side_sample(docs, t, outs, PLt):
    """팀 t의 라인업 표본: (득점 4쿼터, 실점 4쿼터, 경기수). 결장자 없이 뛰고 주전 3명이 뛴 경기."""
    core = [p["name"] for p in sorted(PLt, key=lambda p: -p["min"])[:5] if p["name"] not in outs]
    G = [d for d in docs if t in d["teams"] and all(not played(d, t, o) for o in outs) and all(played(d, t, c) for c in core[:3])]
    return G


def feats(docs, home, away, hv, tv, outs_h, outs_a, PL):
    """docs = 이 경기 이전 경기들. 반환 {feat: (t[4], m[4]) or None}"""
    opp = lambda d, t: d["away"] if t == d["home"] else d["home"]
    tf = lambda G, t: avg([qpts(d, t) for d in G]); ta = lambda G, t: avg([qpts(d, opp(d, t)) for d in G])
    allh = [d for d in docs if home in d["teams"]]; alla = [d for d in docs if away in d["teams"]]
    out = {}
    # lp / tm : 두 팀 쿼터 득점·실점 결합
    def combine(Gh, Ga):
        if not Gh or not Ga: return None
        hf, ha, af, aa = tf(Gh, home), ta(Gh, home), tf(Ga, away), ta(Ga, away)
        hp = [(hf[i] + aa[i]) / 2 for i in range(4)]; ap = [(af[i] + ha[i]) / 2 for i in range(4)]
        return ([hp[i] + ap[i] for i in range(4)], [hp[i] - ap[i] for i in range(4)])
    Gh = side_sample(docs, home, outs_h, PL.get(home, {}).get("players", [])) or allh
    Ga = side_sample(docs, away, outs_a, PL.get(away, {}).get("players", [])) or alla
    out["lp"] = combine(Gh, Ga); out["tm"] = combine(allh, alla)
    out["n_lp"] = (len(Gh), len(Ga))
    # ln : 기준점이 비슷한 리그 경기
    cand = [d for d in docs if (d.get("lines") or {}).get("close", {}).get("spread") is not None and d["lines"]["close"].get("total") is not None]
    if len(cand) >= 10 and hv is not None and tv is not None:
        dist = lambda d: np.hypot((d["lines"]["close"]["spread"] - hv) / LN_SP, (d["lines"]["close"]["total"] - tv) / LN_TV)
        near = sorted(cand, key=dist)[:LN_K]
        qt = np.mean([[d["periods"][str(q)].get(d["home"], 0) + d["periods"][str(q)].get(d["away"], 0) for q in (1, 2, 3, 4)] for d in near], axis=0)
        qm = np.mean([[d["periods"][str(q)].get(d["home"], 0) - d["periods"][str(q)].get(d["away"], 0) for q in (1, 2, 3, 4)] for d in near], axis=0)
        dtv = tv - np.mean([d["lines"]["close"]["total"] for d in near]); dhv = (-hv) - np.mean([-d["lines"]["close"]["spread"] for d in near])
        out["ln"] = ([float(x + dtv / 4) for x in qt], [float(x + dhv / 4) for x in qm])
        out["n_ln"] = len(near)
    else: out["ln"] = None
    # hh : 올 시즌 맞대결
    H = [d for d in docs if set(d["teams"]) == {home, away}]
    if H:
        ts = [[d["periods"][str(q)].get(home, 0) + d["periods"][str(q)].get(away, 0) for q in (1, 2, 3, 4)] for d in H]
        ms = [[d["periods"][str(q)].get(home, 0) - d["periods"][str(q)].get(away, 0) for q in (1, 2, 3, 4)] for d in H]
        out["hh"] = (list(np.mean(ts, axis=0)), list(np.mean(ms, axis=0))); out["n_hh"] = len(H)
    else: out["hh"] = None
    return out


# ---------------- 합성 적용 ----------------
def apply(sim_t, sim_m, F, W):
    """sim_t/sim_m: 쿼터 4개 평균. F: feats() 결과. W: qblend.json (채택된 타깃만 적용).
    쿼터 사이 '모양'만 바꾼다 — 4쿼터 합(경기 전체 예측·픽)은 그대로. 반환 (t[4], m[4])"""
    res = {}
    for tgt, base, key in (("t", sim_t, 0), ("m", sim_m, 1)):
        w = (W or {}).get(tgt) or {}; out = list(base)
        if w.get("adopted") and w.get("w"):
            adj = np.zeros(4)
            for k, wk in w["w"].items():
                f = F.get(k)
                if f is None or not wk: continue
                d = np.array([f[key][i] - base[i] for i in range(4)]); adj += wk * (d - d.mean())
            out = [base[i] + float(adj[i]) for i in range(4)]
        res[tgt] = out
    return res["t"], res["m"]


# ---------------- 학습·검증 ----------------
def design(rows, use, tgt):
    """행 = 경기 × 쿼터(4). X = 재료 − 시뮬, y = 실제 − 시뮬. 경기 안에서 평균을 빼서 '쿼터 모양'만 남긴다."""
    X, Y = [], []
    key = 0 if tgt == "t" else 1
    for r in rows:
        sim = r["sim_t"] if tgt == "t" else r["sim_m"]; act = r["act_t"] if tgt == "t" else r["act_m"]
        x = np.array([[(r["F"][k][key][i] - sim[i]) if r["F"].get(k) else 0.0 for k in use] for i in range(4)]).reshape(4, len(use))
        y = np.array([act[i] - sim[i] for i in range(4)])
        X.append(x - x.mean(0, keepdims=True)); Y.append(y - y.mean())
    return (np.vstack(X) if X else np.zeros((0, len(use)))), (np.concatenate(Y) if Y else np.zeros(0))


def fit_w(X, y, lam):
    return np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y) if X.shape[1] else np.zeros(0)


def rolling(rows, use, tgt, lam, start=70, step=10):
    """시간 순서로 과거만 학습해 다음 구간을 예측 (미래 정보 없음). 모델 오차·시뮬 오차·전/후반 비교."""
    em, eb = [], []
    for s in range(start, len(rows), step):
        Xt, yt = design(rows[:s], use, tgt); Xe, ye = design(rows[s:s + step], use, tgt)
        w = fit_w(Xt, yt, lam); em += list(ye - Xe @ w); eb += list(ye)
    em, eb = np.array(em), np.array(eb); h = len(em) // 2
    rm = lambda a: float(np.sqrt((a ** 2).mean()))
    return dict(n=len(em) // 4, rmse=rm(em), rmse0=rm(eb), mae=float(np.abs(em).mean()), mae0=float(np.abs(eb).mean()),
                d1=rm(em[:h]) - rm(eb[:h]), d2=rm(em[h:]) - rm(eb[h:]))


def build_rows():
    docs = load_docs(); byid = {d["id"]: d for d in docs}
    PL = load(os.path.join(BACK, "players.json"), {})
    BT = load(os.path.join(MODEL, "bt", "bt_log.json"), [])
    rows = []
    for r in BT:
        d = byid.get(r["id"])
        if not d: continue
        prior = [x for x in docs if x["start"] < d["start"]]
        outs = {t: [p["name"] for p in PL.get(t, {}).get("players", []) if p["min"] >= 12 and not played(d, t, p["name"])] for t in (d["home"], d["away"])}
        F = feats(prior, d["home"], d["away"], r["hv"], r["tv"], outs[d["home"]], outs[d["away"]], PL)
        qh = qpts(d, d["home"]); qa_ = qpts(d, d["away"])
        rows.append(dict(id=r["id"], date=r["date"], sim_t=r["qt"], sim_m=r["qm"], act_t=[qh[i] + qa_[i] for i in range(4)],
                         act_m=[qh[i] - qa_[i] for i in range(4)], F=F))
    rows.sort(key=lambda r: (r["date"], r["id"]))
    return rows


SETS = {"라인업": ["lp"], "팀습관": ["tm"], "기준점": ["ln"], "맞대결": ["hh"],
        "라인업+기준점": ["lp", "ln"], "라인업+팀습관+기준점": ["lp", "tm", "ln"], "전부": ["lp", "tm", "ln", "hh"]}
LAMS = (30.0, 300.0)
NAMES = {"lp": "라인업 패턴", "tm": "팀 쿼터 습관", "ln": "기준점 비슷한 경기", "hh": "맞대결"}


def ok(v):   # 채택 기준: 전·후반 모두 시뮬보다 낫고, MAE도 나빠지지 않을 것
    return v["d1"] < 0 and v["d2"] < 0 and v["mae"] <= v["mae0"] + 0.003


def run_fit(save_out=True, verbose=True):
    rows = build_rows()
    if len(rows) < 90:
        if verbose: print("표본 부족", len(rows))
        return None
    out = dict(n=len(rows), upto=rows[-1]["date"], rule="시간순 롤링 검증에서 전반·후반 모두 시뮬보다 낫고 MAE가 나빠지지 않을 때만 채택 (쿼터 모양만 조정, 4쿼터 합은 불변)")
    for tgt in ("t", "m"):
        cands = []
        for nm, use in SETS.items():
            for lam in LAMS:
                v = rolling(rows, use, tgt, lam); cands.append((nm, use, lam, v))
        passing = [c for c in cands if ok(c[3])]
        base = cands[0][3]
        res = dict(base_rmse=round(base["rmse0"], 3), base_mae=round(base["mae0"], 3), n_test=base["n"], adopted=False,
                   tried=[dict(set=c[0], lam=c[2], rmse=round(c[3]["rmse"], 3), d1=round(c[3]["d1"], 3), d2=round(c[3]["d2"], 3), ok=ok(c[3])) for c in cands])
        if passing:
            nm, use, lam, v = min(passing, key=lambda c: c[3]["rmse"] - c[3]["rmse0"])
            X, y = design(rows, use, tgt); w = fit_w(X, y, lam)
            res.update(adopted=True, set=nm, lam=lam, w={k: round(float(x), 4) for k, x in zip(use, w)},
                       rmse=round(v["rmse"], 3), mae=round(v["mae"], 3), gain=round(v["rmse0"] - v["rmse"], 3))
        out[tgt] = res
        if verbose:
            print("[총점]" if tgt == "t" else "[마진]", "시뮬 단독 쿼터 RMSE %.3f MAE %.3f (검증 %d경기)" % (res["base_rmse"], res["base_mae"], res["n_test"]))
            for c in res["tried"]: print("   %-16s λ%-4d RMSE %.3f (전반 %+.3f 후반 %+.3f) %s" % (c["set"], c["lam"], c["rmse"], c["d1"], c["d2"], "채택 후보" if c["ok"] else ""))
            print("   →", ("채택: %s %s (RMSE %.3f→%.3f)" % (res["set"], res["w"], res["base_rmse"], res["rmse"])) if res["adopted"] else "채택 없음 — 시뮬 그대로")
    if save_out: save(QB_PATH, out)
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "fit": run_fit()
    elif len(sys.argv) > 1 and sys.argv[1] == "report": print(json.dumps(load(QB_PATH, {}), ensure_ascii=False, indent=1))
