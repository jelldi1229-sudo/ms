"""Season team profile from the data-center boxes -> teams.json opp_s3 / opp_p3 (matchup inputs for sim.py).
python3 teamstats.py [backfill/docs]   (ESPN boxes written by backfill/espn.py)
3PA share allowed (opp_s3) is fairly stable -> blended with league avg at k=8 games.
3P% allowed (opp_p3) is mostly shooting luck -> heavy regression, k=25 games (~half the effect of the raw number even at 25 g)."""
import json, glob, os, sys
T = json.load(open("teams.json")); agg = {}
for p in glob.glob(os.path.join(sys.argv[1] if len(sys.argv) > 1 else "backfill/docs", "*.json")):
    b = json.load(open(p))
    for t in b["teams"]:
        o = b["away"] if t == b["home"] else b["home"]; op = b["ts"].get(o, {})
        a = agg.setdefault(t, {"g": 0, "ofga": 0, "otpa": 0, "otpm": 0})
        a["g"] += 1; a["ofga"] += op.get("fga") or 0; a["otpa"] += op.get("tpa") or 0; a["otpm"] += op.get("tpm") or 0
        sc = b.get("score") or {}
        if sc.get(t) is not None and sc.get(o) is not None: a["w"] = a.get("w", 0) + (sc[t] > sc[o]); a["l"] = a.get("l", 0) + (sc[t] < sc[o])
LG_S3, LG_P3, K, K3 = 0.39, 0.36, 8, 25
for t, a in agg.items():
    if t not in T or not a["ofga"] or not a["otpa"]: continue
    w, w3 = a["g"] / (a["g"] + K), a["g"] / (a["g"] + K3)
    T[t]["opp_s3"] = round(w * a["otpa"] / a["ofga"] + (1 - w) * LG_S3, 4); T[t]["opp_p3"] = round(w3 * a["otpm"] / a["otpa"] + (1 - w3) * LG_P3, 4)
    T[t]["rec"] = f'{a.get("w", 0)}-{a.get("l", 0)}'   # 11/6: rec 가 10/27 값에 멈춰 있었음(보드 표시·ensemble 경기 수 판정이 틀림) → 매일 박스에서 계산
    print(t, a["g"], T[t]["rec"], "opp_s3", T[t]["opp_s3"], "opp_p3", T[t]["opp_p3"])
json.dump(T, open("teams.json", "w"), ensure_ascii=False, indent=1)

# 11/6 입력값 재점검: s3·p3·sft·tov(득점 분포 모양)가 지난 시즌 사전값에 멈춰 있었음(ORL 턴오버 0.138 vs 실측 0.181, NOP 3점 비중 0.371 vs 0.261 등).
# 시뮬은 평균을 off/de 목표에 맞춰 다시 조정하므로 평균은 안 바뀌고 분포 모양·피로 수비 효과(상대 s3)·태그만 영향.
# 리그 전체 수준은 사전값 그대로 두고(정의 차이: 박스 TOV·3PA/포세션), 팀의 리그 대비 상대 위치만 시즌 기록으로 수축 갱신.
# 수축 k(경기): 3점 비중 8, 턴오버 15, 자유투 비중 15, 3P% 60(대부분 운). off/de·pace 는 손대지 않음 — 워크포워드에서 시즌 기록을 섞을수록
# 토탈 MAE 14.01→14.78·시장 대비 방향 58→50/92 로 나빠졌고, 페이스도 MAE 3.65 그대로(research/stale_audit 1106).
SP = json.load(open("teams_shape_prior.json")) if os.path.exists("teams_shape_prior.json") else None
if SP:
    sh = {}
    for p in glob.glob(os.path.join(sys.argv[1] if len(sys.argv) > 1 else "backfill/docs", "*.json")):
        b = json.load(open(p))
        for t in b["teams"]:
            s_ = b["ts"].get(t, {}); a = sh.setdefault(t, {"g": 0, "poss": 0, "tpa": 0, "tpm": 0, "fta": 0, "tov": 0})
            if not s_.get("poss"): continue
            a["g"] += 1
            for k in ("poss", "tpa", "tpm", "fta", "tov"): a[k] += s_.get(k) or 0
    act = {t: {"s3": a["tpa"] / a["poss"], "p3": a["tpm"] / a["tpa"] if a["tpa"] else None, "sft": 0.44 * a["fta"] / a["poss"], "tov": a["tov"] / a["poss"]} for t, a in sh.items() if a["poss"]}
    KS = {"s3": 8, "p3": 60, "sft": 15, "tov": 15}
    for k, kk in KS.items():
        tl = [t for t in act if t in SP and act[t][k] is not None]
        lg_act = sum(act[t][k] for t in tl) / len(tl); lg_pr = sum(SP[t][k] for t in tl) / len(tl)
        for t in tl:
            w = sh[t]["g"] / (sh[t]["g"] + kk)
            T[t][k] = round(SP[t][k] + w * ((act[t][k] - lg_act) - (SP[t][k] - lg_pr)), 4)
    json.dump(T, open("teams.json", "w"), ensure_ascii=False, indent=1); print("shape refreshed", {t: {k: T[t][k] for k in KS} for t in ("ORL", "NOP")})
