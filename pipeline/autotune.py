"""경기 전 모델 자동 업그레이드 (주 1회, GitHub Actions).
백테스트(pipeline/backtest.py)로 파라미터 후보를 하나씩 바꿔 보고,
  · 앞 60% 날짜(학습 구간)에서 오차가 줄고
  · 뒤 40% 날짜(검증 구간)에서도 오차가 줄고 핸디·언오버 적중률이 떨어지지 않을 때만
model/params.json 에 채택한다. 최종 확인은 운영과 같은 5만 회로 한다. 기록: model/upgrade_log.json"""
import json, os, sys, subprocess, datetime as dt
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, load, save, now_kst

HERE = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable
PF = os.path.join(MODEL, "params.json"); LOG = os.path.join(MODEL, "upgrade_log.json")
P = load(PF)
GRID = {   # 키: 지금 값에서 시험할 변화량
    "lg_ortg": [-1.0, -0.5, 0.5, 1.0], "pace_bias": [-1.0, -0.5, 0.5, 1.0], "home_edge": [-0.5, 0.5],
    "moved_pull": [-0.25, 0.25], "form_env": [-0.025, 0.025], "form_ind": [-0.015, 0.015],
    "nudge_alpha": [-0.01, 0.02], "mkt_w": [-0.02, 0.03], "lineup_w_dpm": [-0.2, 0.2], "margin_extra_sd": [-2.0, 2.0],
}
LIMITS = {"lg_ortg": (105, 118), "pace_bias": (-5, 3), "home_edge": (0, 3), "moved_pull": (0, 1), "form_env": (0, 0.1), "form_ind": (0, 0.06),
          "nudge_alpha": (0.0, 0.1), "mkt_w": (0, 0.2), "lineup_w_dpm": (0.4, 1.4), "margin_extra_sd": (0, 16)}
def run(sets, n):
    out = os.path.join(MODEL, "bt", "tmp_tune.json")
    a = [PY, os.path.join(HERE, "backtest.py"), "--quiet", "--n", str(n), "--out", out]
    for k, v in sets.items(): a += ["--set", f"{k}={json.dumps(v)}"]
    subprocess.run(a, check=True, capture_output=True, text=True)
    return load(out)
def score(rows):
    if not rows: return None
    am = np.array([r["fh"] - r["fa"] for r in rows]); at = np.array([r["fh"] + r["fa"] for r in rows])
    m = np.array([r["m"] for r in rows]); t = np.array([r["t"] for r in rows]); hv = np.array([r["hv"] for r in rows]); tv = np.array([r["tv"] for r in rows])
    g1, r1, g2, r2 = m + hv, am + hv, t - tv, at - tv
    k1, k2 = (g1 != 0) & (r1 != 0), (g2 != 0) & (r2 != 0)
    br = np.mean([(r["p_ah"] - (1 if r["fh"] - r["fa"] + r["hv"] > 0 else 0)) ** 2 for r in rows]) + np.mean([(r["p_ou"] - (1 if r["fh"] + r["fa"] > r["tv"] else 0)) ** 2 for r in rows])
    return dict(J=float(np.mean(np.abs(am - m)) + np.mean(np.abs(at - t)) + 20 * br), mae_m=float(np.mean(np.abs(am - m))), mae_t=float(np.mean(np.abs(at - t))),
                ah=int(((g1 > 0) == (r1 > 0))[k1].sum()), ahn=int(k1.sum()), ou=int(((g2 > 0) == (r2 > 0))[k2].sum()), oun=int(k2.sum()), n=len(rows))
def split(rows):
    ds = sorted({r["date"] for r in rows}); cut = ds[int(len(ds) * 0.6)]
    return [r for r in rows if r["date"] < cut], [r for r in rows if r["date"] >= cut]
rate = lambda s, k: s[k] / max(1, s[k + "n"])

N_FAST = int(os.environ.get("TUNE_N", 10000))
base = run({}, N_FAST); btr, bte = split(base); s_tr, s_te = score(btr), score(bte)
print("기준", {k: round(v, 3) if isinstance(v, float) else v for k, v in s_te.items()})
best = {}; cur_tr = s_tr
for key, deltas in GRID.items():
    if key not in P: continue
    lo, hi = LIMITS[key]; cand = []
    for d in deltas:
        v = round(min(hi, max(lo, P[key] + d)), 4)
        if v == P[key]: continue
        rows = run({**best, key: v}, N_FAST); tr, te = split(rows); a, b = score(tr), score(te)
        cand.append((a["J"], v, a, b)); print(f"  {key}={v}: 학습 J {a['J']:.3f} (기준 {cur_tr['J']:.3f}) · 검증 J {b['J']:.3f}", flush=True)
    if cand:
        j, v, a, b = min(cand, key=lambda x: x[0])
        if j < cur_tr["J"] - 0.10: best[key] = v; cur_tr = a   # 1만 회 시뮬 잡음보다 큰 개선만
entry = dict(date=now_kst().strftime("%Y-%m-%d"), base_test={k: round(v, 3) if isinstance(v, float) else v for k, v in s_te.items()}, tried=list(GRID), proposal=best)
if best:
    full = run(best, 50000); base50 = run({}, 50000)
    _, te_new = split(full); _, te_old = split(base50); a, b = score(te_new), score(te_old)
    ok = a["J"] < b["J"] - 0.02 and rate(a, "ah") >= rate(b, "ah") and rate(a, "ou") >= rate(b, "ou")
    entry.update(test_old={k: round(v, 3) if isinstance(v, float) else v for k, v in b.items()}, test_new={k: round(v, 3) if isinstance(v, float) else v for k, v in a.items()}, adopted=bool(ok))
    if ok:
        entry["before"] = {k: P[k] for k in best}; P.update(best); P["_autotune"] = f"{entry['date']} 자동 업그레이드: " + ", ".join(f"{k} {entry['before'][k]}→{v}" for k, v in best.items())
        save(PF, P); print("채택:", best)
    else: print("보류: 5만 회 검증 구간에서 나아지지 않음", a, b)
else:
    entry["adopted"] = False; print("후보 없음: 학습 구간에서 의미 있게 나아지는 변경이 없음")
log = load(LOG, []) or []; log.append(entry); save(LOG, log[-52:])
subprocess.run([PY, os.path.join(HERE, "backtest.py"), "--quiet"], check=True)   # 현재(채택 후) 모델로 백테스트 기록 갱신
