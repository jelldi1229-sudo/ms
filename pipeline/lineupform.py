"""라인업 분석 (전력 탭 표시용, 픽 계산에는 쓰지 않음)
결장자를 뺀 예상 로테이션으로 이번 시즌 비슷한 라인업이었던 경기를 가중해서 팀 공수를 다시 본다.
- 예상 로테이션: 최근 15경기에 뛴 선수 − 결장자. 예상 출전시간 = 최근 뛴 10경기 평균(합 240분에 맞춤)
- 선수 예상 득점: 분당 득점(최근 15경기, 팀 평균 쪽으로 60분 수축) × 예상 출전시간, 기복 = 최근 10경기 득점 표준편차
- 비슷한 라인업 경기: 경기마다 출전시간 차이로 가중(차이 작을수록, 최근일수록 크게). 상대 수준 보정한 공격·수비 레이팅
- 검증(2시즌 1,281경기): 시즌 평균보다 정확(핸디 방향 46.5% → 50.6%, 마진 오차 11.74 → 11.56)하지만 시장 라인(11.11)보다는 못해서 픽에는 안 섞음
"""
import os, json, glob, math, collections, datetime as dt
import numpy as np
from common import BACK

_C = {}

def _load():
    if _C: return _C
    G = []
    for f in glob.glob(os.path.join(BACK, "docs", "*.json")):
        try: x = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        if x.get("status") != "closed": continue
        try: d = (dt.datetime.strptime(x["start"], "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date().isoformat()
        except Exception: continue
        h, a = x["home"], x["away"]; ts = x.get("ts") or {}
        try: po = lambda t: ts[t]["fga"] + 0.44 * ts[t]["fta"] - ts[t]["oreb"] + ts[t]["tov"]; poss = (po(h) + po(a)) / 2
        except Exception: continue
        P = lambda t: {p["n"]: (p.get("min") or 0, p.get("pts") or 0) for p in (x.get("ps") or {}).get(t, []) if p.get("played") and p.get("min")}
        G.append(dict(d=d, h=h, a=a, hp=x["score"][h], ap=x["score"][a], poss=poss, ph=P(h), pa=P(a)))
    G.sort(key=lambda g: (g["d"], g["h"]))
    H = collections.defaultdict(list)
    for g in G:
        for T, O, pf, pa, pl, home in ((g["h"], g["a"], g["hp"], g["ap"], g["ph"], True), (g["a"], g["h"], g["ap"], g["hp"], g["pa"], False)):
            H[T].append(dict(d=g["d"], opp=O, pf=pf, pa=pa, poss=g["poss"], pl=pl, home=home))
    allg = [x for v in H.values() for x in v]; P_ = sum(x["poss"] for x in allg) or 1
    LG = 100 * sum(x["pf"] for x in allg) / P_
    SR = {}
    for t, v in H.items():
        p = sum(x["poss"] for x in v); SR[t] = (100 * sum(x["pf"] for x in v) / p, 100 * sum(x["pa"] for x in v) / p)
    _C.update(H=H, LG=LG, SR=SR)
    return _C

def team_view(team, date_et, outs=()):
    try:
        c = _load(); H = [x for x in c["H"].get(team, []) if x["d"] < date_et]; LG, SR = c["LG"], c["SR"]
        if len(H) < 5: return None
        outs = set(outs)
        def adj(x):
            o = SR.get(x["opp"], (LG, LG)); return x["pf"] / x["poss"] * 100 - (o[1] - LG), x["pa"] / x["poss"] * 100 - (o[0] - LG)
        A = [adj(x) for x in H]
        R15 = H[-15:]; pl = collections.defaultdict(list)
        for x in R15:
            for n, (mn, pt) in x["pl"].items(): pl[n].append((mn, pt))
        tpm = sum(x["pf"] for x in R15) / max(1, sum(sum(m for m, _ in x["pl"].values()) for x in R15))
        cand = {n: v for n, v in pl.items() if len(v) >= 2 or (v and R15[-1]["pl"].get(n))}
        R10 = H[-10:]
        def exp_min(n, v):   # 뛸 때 평균 출전시간 × (주전급이 아니면) 최근 10경기 출전 비율
            mw = float(np.mean([m for m, _ in v[-10:]])); rate = sum(1 for x in R10 if n in x["pl"]) / len(R10)
            return mw if mw >= 22 else mw * max(rate, 0.3 if mw >= 15 else 0.0)
        exp = {n: exp_min(n, v) for n, v in cand.items() if n not in outs}
        exp = {n: m for n, m in exp.items() if m >= 6}
        sc = 240 / sum(exp.values()) if exp else 1
        exp = {n: min(42, m * sc) for n, m in exp.items()}
        W = []
        for i, x in enumerate(H):
            D = sum(abs(exp.get(n, 0) - x["pl"].get(n, (0, 0))[0]) for n in set(exp) | set(x["pl"])) / 240
            W.append(math.exp(-D / 0.3) * 0.98 ** (len(H) - 1 - i))
        W = np.array(W); W = W / W.sum()
        offM = float(np.dot(W, [a[0] for a in A])); defM = float(np.dot(W, [a[1] for a in A]))
        offS = float(np.mean([a[0] for a in A])); defS = float(np.mean([a[1] for a in A]))
        sd = float(np.sqrt(np.dot(W, [((a[0] - a[1]) - (offM - defM)) ** 2 for a in A])))
        paceM = float(np.dot(W, [x["poss"] for x in H]))
        rot = []
        for n, m in sorted(exp.items(), key=lambda kv: -kv[1]):
            v = pl.get(n, []); mins = sum(a for a, _ in v); pts = sum(b for _, b in v)
            rate = (pts + tpm * 60) / (mins + 60); last = [b for _, b in v[-10:]]
            rot.append(dict(n=n, min=round(m, 1), pts=round(m * rate, 1), ppg=round(float(np.mean(last)), 1) if last else 0, sd=round(float(np.std(last)), 1) if len(last) >= 3 else None))
        out_core = []
        for n in outs:
            v = pl.get(n)
            if v: out_core.append(dict(n=n, min=round(float(np.mean([m for m, _ in v])), 1), ppg=round(float(np.mean([b for _, b in v])), 1)))
        out_core.sort(key=lambda r: -r["min"])
        idx = np.argsort(-W)[:5]
        sim = [dict(d=H[i]["d"], opp=H[i]["opp"], home=H[i]["home"], pf=H[i]["pf"], pa=H[i]["pa"], w=round(float(W[i] / W.max()), 2)) for i in sorted(idx, key=lambda i: H[i]["d"], reverse=True)]
        top = [H[i] for i in range(len(H)) if W[i] >= 0.5 * W.max()]
        return dict(n=len(H), neff=round(float(1 / np.sum(W ** 2)), 1), offM=round(offM - LG, 1), defM=round(defM - LG, 1), netM=round(offM - defM, 1),
                    offS=round(offS - LG, 1), defS=round(defS - LG, 1), netS=round(offS - defS, 1), sd=round(sd, 1), pace=round(paceM, 1),
                    rec=[sum(1 for x in top if x["pf"] > x["pa"]), sum(1 for x in top if x["pf"] < x["pa"])],
                    proj=round(sum(r["pts"] for r in rot), 1), rot=rot[:10], outs=out_core, sim=sim)
    except Exception as e:
        print("lineupform 실패:", team, repr(e)); return None

def game_view(home, away, date_et, outs_h=(), outs_a=(), hca=2.0):
    H, A = team_view(home, date_et, outs_h), team_view(away, date_et, outs_a)
    if not H or not A: return None
    pace = (H["pace"] + A["pace"]) / 2
    ph = (H["offM"] + A["defM"] + hca / 2) * pace / 100; pa = (A["offM"] + H["defM"] - hca / 2) * pace / 100
    lg = _load()["LG"]; base = lg * pace / 100
    return dict(h=H, a=A, m=round(ph - pa, 1), t=round(2 * base + ph + pa, 1), hs=round(base + ph, 1), as_=round(base + pa, 1))
