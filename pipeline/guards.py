"""팀별 1번·2번 유형 정리 (이번 시즌 박스스코어로 계산) → model/guards.json
- 주전 1번·2번: 팀 최근 15경기 선발 중 가드(없으면 센터 아닌 선발) — 선발 횟수가 많은 두 명, 그중 어시스트가 많은 쪽이 1번
- 오늘 1번·2번: RotoWire 예상 선발 순서(1번, 2번)가 있으면 그것
- 지표(시즌 전체, 이적 전 팀 포함): 출전, 분, 득점, 어시스트, 턴오버, 어시스트/턴오버, AST%(코트에 있을 때 동료 야투 중 내 어시스트 비율),
  USG%(공격 마무리 비율), TOV%(공격 마무리 중 턴오버 비율), TS%, eFG%, 3점 시도 비중, 자유투 얻기, 36분당 스틸, 36분당 득실(+/-), 경기 점수(GmSc) 36분당
- 리그 가드 순위(15경기·평균 20분 이상 가드 기준)와 유형·강점·약점 꼬리표"""
import json, os, glob, re, unicodedata
from collections import defaultdict
from common import MODEL, BACK, load, save, now_kst

def nm(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", n); return re.sub(r"[^a-z]", "", n)

docs = []
for f in glob.glob(os.path.join(BACK, "docs/*.json")):
    d = json.load(open(f))
    if d.get("ps") and d.get("ts") and d.get("status") in (None, "final", "closed", "post") or (d.get("ps") and d.get("score")):
        docs.append(d)
docs.sort(key=lambda d: (d["date"], str(d.get("start") or "")))
KO = load(os.path.join(MODEL, "names_ko.json"), {}) or {}

P = defaultdict(lambda: defaultdict(float)); TEAM = {}; LAST = defaultdict(list); POS = {}; NAME = {}
TG = defaultdict(list)   # 팀별 경기: 선발 명단
for d in docs:
    for t, pl in d["ps"].items():
        ts = d["ts"].get(t) or {}
        if not ts.get("fga"): continue
        tmin = sum(p.get("min") or 0 for p in pl) or 240
        tposs = ts["fga"] + 0.44 * ts.get("fta", 0) + ts.get("tov", 0)
        TG[t].append([(nm(p["n"]), p.get("pos")) for p in pl if p.get("starter") and p.get("played")])
        for p in pl:
            m = p.get("min") or 0
            if not p.get("played") or m <= 0: continue
            k = nm(p["n"]); NAME[k] = p["n"]; TEAM[k] = t; POS[k] = p.get("pos")
            s = P[k]; s["gp"] += 1; s["min"] += m
            for f_ in ("pts", "ast", "tov", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "stl", "blk", "oreb", "reb", "pf", "pm"):
                s[f_] += p.get(f_) or 0
            share = m / (tmin / 5)
            s["u_den"] += share * tposs; s["a_den"] += share * ts["fgm"] - (p.get("fgm") or 0)
            if p.get("starter"): s["gs"] += 1
            LAST[k].append(dict(d=d["date"], t=t, pts=p.get("pts") or 0, ast=p.get("ast") or 0, tov=p.get("tov") or 0, min=m))

def met(k):
    s = P[k]; g = s["gp"] or 1; mn = s["min"] or 1
    fga, fta = s["fga"], s["fta"]; poss = fga + 0.44 * fta + s["tov"]
    gmsc = s["pts"] + 0.4 * s["fgm"] - 0.7 * fga - 0.4 * (fta - s["ftm"]) + 0.7 * s["oreb"] + 0.3 * (s["reb"] - s["oreb"]) + s["stl"] + 0.7 * s["ast"] + 0.7 * s["blk"] - 0.4 * s["pf"] - s["tov"]
    l10 = LAST[k][-10:]
    return dict(n=NAME[k], ko=KO.get(NAME[k]), team=TEAM[k], pos=POS[k], gp=int(s["gp"]), gs=int(s["gs"]), mpg=round(mn / g, 1),
                pts=round(s["pts"] / g, 1), ast=round(s["ast"] / g, 1), tov=round(s["tov"] / g, 1),
                ato=round(s["ast"] / s["tov"], 2) if s["tov"] else None,
                astp=round(100 * s["ast"] / s["a_den"], 1) if s["a_den"] > 0 else None,
                usg=round(100 * poss / s["u_den"], 1) if s["u_den"] > 0 else None,
                tovp=round(100 * s["tov"] / poss, 1) if poss else None,
                ts=round(s["pts"] / (2 * (fga + 0.44 * fta)), 3) if fga + fta else None,
                efg=round((s["fgm"] + 0.5 * s["tpm"]) / fga, 3) if fga else None,
                tpar=round(s["tpa"] / fga, 2) if fga else None, tp=round(s["tpm"] / s["tpa"], 3) if s["tpa"] else None,
                ftr=round(fta / fga, 2) if fga else None,
                stl36=round(36 * s["stl"] / mn, 1), tov36=round(36 * s["tov"] / mn, 2), pts36=round(36 * s["pts"] / mn, 1), ast36=round(36 * s["ast"] / mn, 1), pm36=round(36 * s["pm"] / mn, 1), gmsc36=round(36 * gmsc / mn, 1),
                create=round((s["pts"] + 2.3 * s["ast"]) / g, 1),   # 득점 + 어시스트로 만든 점수(어림, 어시스트 1개≈2.3점)
                l10=dict(gp=len(l10), pts=round(sum(x["pts"] for x in l10) / max(len(l10), 1), 1), ast=round(sum(x["ast"] for x in l10) / max(len(l10), 1), 1),
                         tov=round(sum(x["tov"] for x in l10) / max(len(l10), 1), 1)))

# 리그 가드 기준 순위
POOL = [k for k in P if POS.get(k) == "G" and P[k]["gp"] >= 15 and P[k]["min"] / P[k]["gp"] >= 20]
POOLM = {k: met(k) for k in POOL}
def rank(v, key, hi=True):
    vals = sorted([m[key] for m in POOLM.values() if m.get(key) is not None], reverse=hi)
    if v is None or not vals: return None
    return [1 + sum(1 for x in vals if (x > v if hi else x < v)), len(vals)]
RK = [("astp", True), ("usg", True), ("ato", True), ("tovp", False), ("ts", True), ("efg", True), ("tpar", True), ("ftr", True), ("stl36", True), ("pm36", True), ("gmsc36", True), ("pts", True), ("ast", True)]

def kind1(m):   # 1번 유형
    a, u, ato = m["astp"] or 0, m["usg"] or 0, m["ato"] or 0
    if u >= 29 and a >= 30: return "볼을 오래 쥐는 엔진형"
    if u >= 27 and a < 30: return "득점형 1번"
    if a >= 30 and ato >= 2.5: return "정통 조율형"
    if a >= 28: return "조율형(실책 많음)" if ato < 2.2 else "조율형"
    if u < 18 and (m.get("stl36") or 0) >= 1.8: return "수비형 1번(공격은 동료가 맡음)"
    if a < 22 and u < 22: return "공을 덜 만지는 보조형 1번"
    if (m["ato"] or 0) >= 3 and u < 24: return "실책 적은 안정형"
    return "균형형 1번"
def kind2(m):   # 2번 유형
    a, u = m["astp"] or 0, m["usg"] or 0
    if u >= 27: return "1옵션 득점원"
    if a >= 22 and u >= 18: return "보조 조율하는 콤보 2번"
    if u < 18 and (m["tpar"] or 0) >= 0.45: return "3점·수비형(3&D)"
    if (m["tpar"] or 0) >= 0.5 and (m["ts"] or 0) >= 0.58: return "슈터형"
    if (m["ftr"] or 0) >= 0.33: return "돌파형"
    return "균형형 2번"
def tags(m):
    g, b = [], []
    r = m.get("rk", {})
    def top(k, n=10): return r.get(k) and r[k][0] <= n
    def bot(k, n=10): return r.get(k) and r[k][0] > r[k][1] - n
    if top("ts"): g.append(f"슛 효율 리그 가드 {r['ts'][0]}위(TS {m['ts']:.3f})")
    elif bot("ts"): b.append(f"슛 효율이 낮음(TS {m['ts']:.3f}, 가드 {r['ts'][0]}위/{r['ts'][1]})")
    if top("ato"): g.append(f"공 관리 안정(어시스트/턴오버 {m['ato']})")
    if bot("tovp"): b.append(f"턴오버가 많음(공격 마무리 중 {m['tovp']}%가 턴오버)")
    if top("astp"): g.append(f"동료 득점을 많이 만듦(AST% {m['astp']})")
    if top("stl36"): g.append(f"손질·가로채기 좋음(36분당 스틸 {m['stl36']})")
    if top("ftr"): g.append(f"자유투를 많이 얻음(야투 대비 {m['ftr']})")
    if top("gmsc36"): g.append("종합 생산 리그 가드 상위")
    elif bot("gmsc36"): b.append("종합 생산이 가드 하위권")
    if top("pm36"): g.append(f"뛸 때 팀 득실 좋음(36분당 {m['pm36']:+})")
    elif bot("pm36"): b.append(f"뛸 때 팀 득실 나쁨(36분당 {m['pm36']:+})")
    if (m["tpar"] or 0) >= 0.45 and (m["tp"] or 0) < 0.33: b.append(f"3점을 많이 던지는데 성공률 {m['tp']*100:.1f}%")
    return g, b

def pick_regular(t):
    gs = TG.get(t, [])[-15:]; cnt = defaultdict(int); pos = {}
    for st in gs:
        for k, p in st: cnt[k] += 1; pos[k] = p
    cur = [k for k in cnt if TEAM.get(k) == t]   # 지금도 이 팀(트레이드로 떠난 선수 제외)
    gds = sorted([k for k in cur if pos[k] == "G" and cnt[k] >= 3], key=lambda k: -cnt[k])[:2]
    if len(gds) < 2:
        rest = sorted([k for k in cur if pos[k] != "C" and k not in gds and cnt[k] >= 3], key=lambda k: (-(P[k]["tpa"] / max(P[k]["gp"], 1)), -cnt[k]))
        gds += rest[:2 - len(gds)]
    gds.sort(key=lambda k: -(P[k]["ast"] / max(P[k]["gp"], 1)))
    return gds

TRK = load(os.path.join(MODEL, "nbatrack_raw.json"), {}) or {}
TRKP = {nm(k): v for k, v in (TRK.get("P") or {}).items()}
def trk(k, slot):   # NBA.com 추적·플레이 유형 (사용자 브라우저로 받은 스냅샷)
    v = TRKP.get(k)
    if not v: return None, []
    keys = TRK["pk"]; d = dict(zip(keys, v)); t = []
    pnr, iso, spot, offs, ho = d.get("pnr"), d.get("iso"), d.get("spot"), d.get("offscreen"), d.get("handoff")
    if slot == "pg" or (d.get("top_min") or 0) >= 3:
        if d.get("rk_pot_ast") and d["rk_pot_ast"] <= 15: t.append(f"찬스 창출 리그 {d['rk_pot_ast']}위(잠재 어시스트 {d['pot_ast']}개, 어시스트로 만든 점수 {d['ast_pts']}점)")
        if d.get("rk_top") and d["rk_top"] <= 15: t.append(f"공을 오래 쥠 — 볼 소유 시간 리그 {d['rk_top']}위(경기당 {d['top_min']}분, 터치당 {d['sec_touch']}초)")
        elif (d.get("sec_touch") or 9) < 3 and (d.get("pot_ast") or 0) >= 8: t.append(f"공을 빨리 돌림(터치당 {d['sec_touch']}초인데 잠재 어시스트 {d['pot_ast']}개)")
        if pnr and pnr[0] >= 0.35: t.append(f"픽앤롤 주도형(공격의 {round(pnr[0]*100)}%, 득점 효율 상위 {100-pnr[2]}%)" if pnr[2] >= 50 else f"픽앤롤 주도형(공격의 {round(pnr[0]*100)}%) — 효율은 하위권(백분위 {pnr[2]})")
        if iso and iso[0] >= 0.15: t.append(f"1대1을 많이 함(공격의 {round(iso[0]*100)}%, 백분위 {iso[2]})")
        if (d.get("drives") or 0) >= 15: t.append(f"돌파가 많음(경기당 {d['drives']}번, 돌파 뒤 패스 {round((d.get('drive_pass') or 0)*100)}%)")
    if spot and spot[0] >= 0.28: t.append(f"받아서 쏘는 슛 비중 {round(spot[0]*100)}%(백분위 {spot[2]})")
    if offs and offs[0] >= 0.15: t.append(f"스크린 받고 나와 쏘는 슛형(공격의 {round(offs[0]*100)}%, 백분위 {offs[2]})")
    if ho and ho[0] >= 0.15: t.append(f"핸드오프 받는 공격이 많음({round(ho[0]*100)}%)")
    return d, t
RW = (load(os.path.join(BACK, "dbdocs/rw_lineups.json"), {}) or {}).get("teams", {})
out = {}
for t in sorted(TG):
    reg = pick_regular(t)
    if not reg: continue
    e = {}
    for slot, k in zip(("pg", "sg"), reg):
        m = met(k); m["rk"] = {key: rank(m.get(key), key, hi) for key, hi in RK}
        m["type"] = kind1(m) if slot == "pg" else kind2(m)
        m["good"], m["bad"] = tags(m); m["trk"], m["style"] = trk(k, slot); e[slot] = m
    rw = RW.get(t) or {}
    if rw.get("starters"):
        tod = [nm(x[1]) for x in rw["starters"][:2]]
        e["today"] = dict(src="로토와이어 " + (rw.get("status") or "예상"), pg=NAME.get(tod[0], rw["starters"][0][1]), sg=NAME.get(tod[1], rw["starters"][1][1]) if len(tod) > 1 else None)
        for slot, k in zip(("pg", "sg"), tod):
            if k in P and k not in reg:   # 오늘 다른 선수가 그 자리에 나오면 그 선수도 정리
                m = met(k); m["rk"] = {key: rank(m.get(key), key, hi) for key, hi in RK}
                m["type"] = kind1(m) if slot == "pg" else kind2(m); m["good"], m["bad"] = tags(m); m["trk"], m["style"] = trk(k, slot)
                e.setdefault("today_p", {})[slot] = m
    out[t] = e
TD = {t: dict(zip(TRK.get("tk", []), v)) for t, v in (TRK.get("T") or {}).items()}   # 팀 수비: 플레이 유형별 [상대 빈도, 허용 득점/공격, 백분위]
save(os.path.join(MODEL, "guards.json"), dict(asof=now_kst().strftime("%Y-%m-%d %H:%M"), trk_asof=TRK.get("asof"), pool=len(POOL), teams=out, tdef=TD))
print("guards:", len(out), "팀, 가드 비교군", len(POOL))
