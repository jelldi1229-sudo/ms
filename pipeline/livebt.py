"""경기 중 예측 백테스트 — 쿼터가 끝난 시점(1Q·전반·3Q 종료)의 상태로 과거 경기를 재현해서 최종 총점·마진 오차를 잰다.
화면(site/index.html liveProject)과 같은 계산:
  남은 쿼터 기본값 = (1−PW)·시뮬 + PW·비슷한 경기 패턴(라인업·팀 습관·기준점·맞대결 평균)
  + 지금까지 점수가 기본값과 달랐던 만큼 bT·bM 비율로 이어짐/되돌림 (site/data/live_params.json)
  + 리그 전체에서 같은 흐름이었던 경기(5경기 이상)의 최종 예측을 LW 만큼 섞음
PW·LW 후보를 앞 60%(학습)·뒤 40%(검증)로 나눠 비교하고, 지금 쓰는 값보다 학습·검증 둘 다 나을 때만 바꾼다 → model/liveblend.json
(선수 파울·미출전·가비지 타임 보정은 박스스코어가 없어 재현하지 못함. 라인업 패턴은 실제 결장 기준이라 실제보다 약간 낙관적)
python3 pipeline/livebt.py"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, DATA, load, save
import qblend

OUT = os.path.join(MODEL, "liveblend.json")
DEFAULT = (0.5, 0.5)   # 사용자가 정한 현재 값
GRID = [0.0, 0.25, 0.5, 0.75, 1.0]
LG_MIN_N = 5
SQ_BAND = 5


def league(sq, date, k, done_t, done_m, tv, hv):
    dT, dM = done_t - tv * k / 4, done_m + hv * k / 4
    hit = []
    for r in sq:
        if r[0] >= date: continue
        _, _, _, sp, T, h, a = r
        if len(h) < 4: continue
        h0, a0 = sum(h[:k]), sum(a[:k])
        if abs(h0 + a0 - T * k / 4 - dT) <= SQ_BAND and abs(h0 - a0 + sp * k / 4 - dM) <= SQ_BAND:
            H, A = sum(h), sum(a)
            hit.append(((H + A - h0 - a0) - T * (4 - k) / 4, (H - A - h0 + a0) + sp * (4 - k) / 4))
    if len(hit) < LG_MIN_N: return None
    return (done_t + tv * (4 - k) / 4 + np.mean([x[0] for x in hit]), done_m - hv * (4 - k) / 4 + np.mean([x[1] for x in hit]), len(hit))


def project(r, k, PW, LW, lp, sq, date):
    mats = [r["F"][x] for x in ("lp", "tm", "ln", "hh") if r["F"].get(x)]
    bt_, bm_ = list(r["sim_t"]), list(r["sim_m"])
    if mats and PW > 0:
        for i in range(4):
            bt_[i] = (1 - PW) * bt_[i] + PW * np.mean([m[0][i] for m in mats]); bm_[i] = (1 - PW) * bm_[i] + PW * np.mean([m[1][i] for m in mats])
    done_t, done_m = sum(r["act_t"][:k]), sum(r["act_m"][:k])
    devT, devM = done_t - sum(bt_[:k]), done_m - sum(bm_[:k])
    ft = done_t + sum(bt_[k:]) + lp["bT"][k - 1] * devT
    fm = done_m + sum(bm_[k:]) + lp["bM"][k - 1] * devM
    if LW > 0:
        L = league(sq, date, k, done_t, done_m, r["tv"], r["hv"])
        if L: ft, fm = (1 - LW) * ft + LW * L[0], (1 - LW) * fm + LW * L[1]
    return ft, fm


def evaluate(rows, PW, LW, lp, sq, docs_date):
    et, em = [], []
    for r in rows:
        for k in (1, 2, 3):
            ft, fm = project(r, k, PW, LW, lp, sq, docs_date[r["id"]])
            et.append(abs(ft - r["final_t"])); em.append(abs(fm - r["final_m"]))
    return float(np.mean(et)), float(np.mean(em))


def run(save_out=True, verbose=True):
    rows = qblend.build_rows()
    if len(rows) < 100:
        if verbose: print("표본 부족", len(rows))
        return None
    docs = {d["id"]: d for d in qblend.load_docs()}
    BT = {r["id"]: r for r in load(os.path.join(MODEL, "bt", "bt_log.json"), [])}
    docs_date = {}
    for r in rows:
        d = docs[r["id"]]; b = BT[r["id"]]
        r["tv"], r["hv"] = b["tv"], b["hv"]; r["final_t"], r["final_m"] = b["fh"] + b["fa"], b["fh"] - b["fa"]; docs_date[r["id"]] = d["date"]
    sq = load(os.path.join(DATA, "season_q.json"), [])
    lp = load(os.path.join(DATA, "live_params.json"), {}) or {}
    lp = dict(bT=lp.get("bT", [0.02, 0.02, 0.02]), bM=lp.get("bM", [-0.34, -0.20, -0.15]))
    cut = int(len(rows) * 0.6); tr, te = rows[:cut], rows[cut:]
    res = {}
    for pw in GRID:
        for lw in GRID:
            a, b = evaluate(tr, pw, lw, lp, sq, docs_date), evaluate(te, pw, lw, lp, sq, docs_date)
            res[(pw, lw)] = dict(tr=a, te=b)
    score = lambda x: x[0] + x[1]   # 총점·마진 평균 오차 합
    cur, simonly = res[DEFAULT], res[(0.0, 0.0)]
    cand = min(res, key=lambda k: score(res[k]["tr"]))
    better = lambda c: score(res[c]["tr"]) < score(cur["tr"]) and score(res[c]["te"]) < score(cur["te"])
    adopt = cand != DEFAULT and better(cand)
    chosen = cand if adopt else DEFAULT
    out = dict(patW=chosen[0], lgW=chosen[1], adopted_change=bool(adopt), n=len(rows), n_train=len(tr), n_test=len(te), upto=rows[-1]["date"],
               current=dict(w=list(DEFAULT), train=[round(v, 3) for v in cur["tr"]], test=[round(v, 3) for v in cur["te"]]),
               sim_only=dict(train=[round(v, 3) for v in simonly["tr"]], test=[round(v, 3) for v in simonly["te"]]),
               best_train=dict(w=list(cand), train=[round(v, 3) for v in res[cand]["tr"]], test=[round(v, 3) for v in res[cand]["te"]]),
               grid={f"{k[0]}/{k[1]}": dict(train=[round(v, 3) for v in x["tr"]], test=[round(v, 3) for v in x["te"]]) for k, x in res.items()},
               note="오차 = 최종 총점·최종 마진 평균 절대오차 [총점, 마진], 1Q·전반·3Q 종료 시점 평균. PW=비슷한 경기 패턴 비중, LW=리그 전체 비슷한 흐름 비중")
    if verbose:
        f = lambda x: "총점 %.2f · 마진 %.2f" % x
        print("학습 %d경기 / 검증 %d경기 (1Q·전반·3Q 종료 시점 평균 오차)" % (len(tr), len(te)))
        print("  시뮬만(0/0)        학습 %s | 검증 %s" % (f(simonly["tr"]), f(simonly["te"])))
        print("  지금 값(0.5/0.5)   학습 %s | 검증 %s" % (f(cur["tr"]), f(cur["te"])))
        print("  학습 최선 %s   학습 %s | 검증 %s" % (cand, f(res[cand]["tr"]), f(res[cand]["te"])))
        print("  → 사용: PW %.2f / LW %.2f%s" % (chosen[0], chosen[1], " (변경)" if adopt else " (유지)"))
        for pw in GRID: print("   PW %.2f: " % pw + " ".join("LW%.2f %.2f/%.2f" % (lw, res[(pw, lw)]["te"][0], res[(pw, lw)]["te"][1]) for lw in GRID))
    if save_out: save(OUT, out)
    return out


if __name__ == "__main__":
    run()
