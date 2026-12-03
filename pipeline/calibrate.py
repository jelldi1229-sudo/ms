"""실시간 예측 파라미터 자동 업데이트 (매 갱신마다 실행, 하루 한 번만 실제 재계산).
이번 시즌 끝난 경기(마감 라인 + 쿼터 점수)로 '경기 전 예상 대비 초과분이 남은 시간에 얼마나 이어지나'를 다시 맞춘다.
원칙: 새 값이 최근 경기(검증 구간)에서 지금 값보다 오차가 크면 채택하지 않는다."""
import json, os, datetime as dt
import numpy as np
from common import DATA, MODEL, load, save, now_kst

PF = os.path.join(DATA, "live_params.json"); LOG = os.path.join(MODEL, "live_params_log.json")
DEFAULT = {"bT": [0.02, 0.02, 0.02], "bM": [-0.34, -0.20, -0.15], "sdT": 18.0, "sdM": 15.0}
cur = load(PF, None) or dict(DEFAULT, updated=None, n=0)
today = now_kst().strftime("%Y-%m-%d")
if cur.get("checked") == today:
    print("calibrate: 오늘 이미 확인함"); raise SystemExit
SQ = sorted(load(os.path.join(DATA, "season_q.json"), []), key=lambda r: r[0])
rows = [r for r in SQ if len(r[5]) >= 4]
def xy(rs, k):
    X, Y, XM, YM = [], [], [], []
    for _, _, _, sp, T, h, a in rs:
        h0, a0, H, A = sum(h[:k]), sum(a[:k]), sum(h[:4]), sum(a[:4])
        X.append(h0 + a0 - T * k / 4); Y.append(H + A - h0 - a0 - T * (4 - k) / 4)
        XM.append(h0 - a0 + sp * k / 4); YM.append(H - A - h0 + a0 + sp * (4 - k) / 4)
    return map(np.array, (X, Y, XM, YM))
def fit(rs):
    p = {"bT": [], "bM": [], "sdT": [], "sdM": []}
    for k in (1, 2, 3):
        X, Y, XM, YM = xy(rs, k)
        bT = float(np.polyfit(X, Y, 1)[0]); bM = float(np.polyfit(XM, YM, 1)[0])
        p["bT"].append(round(bT, 3)); p["bM"].append(round(bM, 3))
        f = np.sqrt((4 - k) / 4); p["sdT"].append((Y - bT * X).std() / f); p["sdM"].append((YM - bM * XM).std() / f)
    p["sdT"] = round(float(np.mean(p["sdT"])), 1); p["sdM"] = round(float(np.mean(p["sdM"])), 1)
    return p
def err(p, rs):   # 남은 시간 총점·마진 예측 오차(RMSE) 합
    e = []
    for i, k in enumerate((1, 2, 3)):
        X, Y, XM, YM = xy(rs, k)
        e.append(np.sqrt(np.mean((Y - p["bT"][i] * X) ** 2)) + np.sqrt(np.mean((YM - p["bM"][i] * XM) ** 2)))
    return float(np.mean(e))
log = load(LOG, []) or []
if len(rows) < 80:
    print("calibrate: 경기 수 부족"); cur["checked"] = today; save(PF, cur); raise SystemExit
cut = int(len(rows) * 0.8); train, test = rows[:cut], rows[cut:]
cand = fit(train)
e_cur, e_new = err(cur, test), err(cand, test)
entry = {"date": today, "n": len(rows), "test_n": len(test), "err_cur": round(e_cur, 3), "err_new": round(e_new, 3)}
if e_new <= e_cur:
    full = fit(rows)
    changed = any(abs(a - b) >= 0.01 for k in ("bT", "bM") for a, b in zip(full[k], cur[k])) or abs(full["sdT"] - cur["sdT"]) >= 0.2 or abs(full["sdM"] - cur["sdM"]) >= 0.2
    cur.update(full, updated=today if changed else cur.get("updated"), n=len(rows))
    entry.update(adopted=True, params=full)
    print(f"calibrate: 채택 (검증 오차 {e_cur:.3f} → {e_new:.3f})", full)
else:
    entry.update(adopted=False, params=cand)
    print(f"calibrate: 보류 — 새 값이 최근 {len(test)}경기에서 더 나쁨 ({e_cur:.3f} → {e_new:.3f})")
cur["checked"] = today; cur["last"] = entry
save(PF, cur); log.append(entry); save(LOG, log[-120:])
