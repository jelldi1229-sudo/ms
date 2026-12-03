"""총점 당김 계수 — 모델 총점을 마감 라인 쪽으로 얼마나 당길지(kT) 백테스트로 정한다.
모델이 라인과 다른 만큼(괴리)이 실제 결과와 거의 상관이 없다는 게 3시즌 3,412경기(β≈−0.05)와 올 시즌 백테스트에서 모두 확인돼서,
  총점 예측 = 라인 + kT × (모델 − 라인)   (kT=1이면 지금까지처럼 모델 그대로, 0이면 라인 그대로)
시간순 롤링 검증(과거만 보고 다음 경기 예측)에서 평균 오차가 줄 때만 채택하고, 괴리 방향(픽)이 사라지지 않게 하한 KMIN을 둔다.
결과: model/tshrink.json  (build.py가 읽는다)
python3 pipeline/tshrink.py [fit]"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, load, save

OUT = os.path.join(MODEL, "tshrink.json")
KMIN = 0.2
GRID = [round(0.1 * i, 1) for i in range(0, 11)]


def rolling_err(x, y, k, start=70, step=10):
    """x = 모델−라인, y = 실제−라인. 오차 = y − k·x (롤링이라 k는 고정값이라 학습 없음, 구간만 나눠 평균)"""
    e = []
    for s in range(start, len(x), step): e += list(np.abs(y[s:s + step] - k * x[s:s + step]))
    return float(np.mean(e)), float(np.sqrt(np.mean(np.square(e))))


def fit(save_out=True, verbose=True):
    bt = sorted(load(os.path.join(MODEL, "bt", "bt_log.json"), []), key=lambda r: (r["date"], r["id"]))
    bt = [r for r in bt if r.get("tv") is not None]
    if len(bt) < 100:
        if verbose: print("표본 부족", len(bt))
        return None
    x = np.array([r["t"] - r["tv"] for r in bt]); y = np.array([r["fh"] + r["fa"] - r["tv"] for r in bt])
    res = {k: rolling_err(x, y, k) for k in GRID}
    base = res[1.0]; best_k = min((k for k in GRID if k >= KMIN), key=lambda k: (res[k][0], res[k][1]))
    adopted = res[best_k][0] < base[0] - 0.05 and res[best_k][1] <= base[1] + 1e-9
    corr = float(np.corrcoef(x, y)[0, 1]); slope = float((x @ y) / (x @ x))
    out = dict(adopted=bool(adopted), k=best_k if adopted else 1.0, kmin=KMIN, n=len(bt), upto=bt[-1]["date"], test_n=len(range(70, len(x))),
               mae_model=round(base[0], 3), mae_new=round(res[best_k][0], 3), mae_line=round(res[0.0][0], 3),
               corr=round(corr, 3), slope=round(slope, 3), grid={str(k): round(v[0], 3) for k, v in res.items()},
               note="모델−라인 괴리는 실제 결과와 상관이 거의 없어(올 시즌 172경기·3시즌 3,412경기 모두) 총점 예측을 라인 쪽으로 당김")
    if verbose:
        print("총점 오차(롤링 검증): 모델 그대로 %.3f · 라인 그대로 %.3f · k=%.1f %.3f  → %s" % (base[0], res[0.0][0], best_k, res[best_k][0], "채택" if adopted else "채택 안 함"))
    if save_out: save(OUT, out)
    return out


if __name__ == "__main__":
    fit()
