"""경기 전 모델(5만 회 시뮬) 자동 채점 + 자동 보정.
1) 끝난 경기의 '경기 시작 전에 고정된' 예측을 model/pred_log.json 에 쌓는다.
2) 적중률(핸디·언오버, 점수 차 구간별), 오차, 편향을 site/data/model_report.json 으로 만든다.
3) 40경기 이상 쌓이면 보정값(총점 오프셋·마진 배율)을 다시 맞추되,
   최근 30% 경기(검증 구간)에서 오차와 적중률이 둘 다 나빠지지 않을 때만 model/calib.json 에 채택한다."""
import json, os, glob
import numpy as np
from common import DATA, MODEL, BACK, load, save, now_kst

LOGF, CALF, CLOG = os.path.join(MODEL, "pred_log.json"), os.path.join(MODEL, "calib.json"), os.path.join(MODEL, "calib_log.json")
log = load(LOGF, []) or []; have = {(r["date"], r["id"]) for r in log}
DOCS = {}
for f in glob.glob(os.path.join(BACK, "docs/*.json")):
    d = json.load(open(f)); DOCS[str(d.get("eid") or d["id"]).lstrip("e")] = d
added = 0
for f in sorted(glob.glob(os.path.join(DATA, "20*.json"))):
    D = load(f, {}) or {}
    for g in D.get("nba", []):
        md = (g.get("m") or {}).get("md"); L = (g.get("m") or {}).get("lines") or {}
        if g.get("status") != "final" or not md or not g.get("score") or (D["date"], g["id"]) in have: continue
        doc = DOCS.get(str(g.get("eid")))
        qa = [[doc["periods"][k].get(doc["home"], 0), doc["periods"][k].get(doc["away"], 0)] for k in sorted(doc["periods"], key=int)] if doc else None
        per = g["m"].get("per") or {}
        log.append(dict(date=D["date"], id=g["id"], home=g["h"]["k"], away=g["a"]["k"], m=md["m"], t=md["t"], hw=md["hw"],
                        p_ah=md.get("p_ah"), p_ou=md.get("p_ou"), hv=L.get("hv"), tv=L.get("tv"), src=L.get("src"),
                        qt=[per.get(f"q{i}", {}).get("t") for i in (1, 2, 3, 4)], qm=[per.get(f"q{i}", {}).get("m") for i in (1, 2, 3, 4)],
                        fh=g["score"]["h"], fa=g["score"]["a"], qa=qa, calib=g["m"].get("calib"), pick=g["m"].get("pick"),
                        p_ou0=md.get("p_ou0"), t0=md.get("t0")))
        have.add((D["date"], g["id"])); added += 1
log.sort(key=lambda r: (r["date"], r["id"])); save(LOGF, log)

def side_hits(rows, kM=1.0, dM=0.0, dT=0.0):
    ah = [0, 0]; ou = [0, 0]
    for r in rows:
        m = kM * r["m"] + dM; t = r["t"] + dT; am = r["fh"] - r["fa"]; at = r["fh"] + r["fa"]
        if r.get("hv") is not None:
            pick, res = (m + r["hv"]) > 0, am + r["hv"]
            if res != 0 and (m + r["hv"]) != 0: ah[1] += 1; ah[0] += (res > 0) == pick
        if r.get("tv") is not None:
            pick, res = t > r["tv"], at - r["tv"]
            if res != 0 and t != r["tv"]: ou[1] += 1; ou[0] += (res > 0) == pick
    return ah, ou
def mae(rows, kM=1.0, dM=0.0, dT=0.0):
    m = np.mean([abs(kM * r["m"] + dM - (r["fh"] - r["fa"])) for r in rows]); t = np.mean([abs(r["t"] + dT - (r["fh"] + r["fa"])) for r in rows])
    return float(m), float(t)
rate = lambda x: round(x[0] / x[1], 3) if x[1] else None
def buckets(rows, key):
    B = [(0, 0.5), (0.5, 1), (1, 2), (2, 3), (3, 5), (5, 99)]; out = []
    for lo, hi in B:
        w = n = 0
        for r in rows:
            if key == "ah" and r.get("hv") is not None:
                gap = r["m"] + r["hv"]; res = (r["fh"] - r["fa"]) + r["hv"]
            elif key == "ou" and r.get("tv") is not None:
                gap = r["t"] - r["tv"]; res = (r["fh"] + r["fa"]) - r["tv"]
            else: continue
            if lo <= abs(gap) < hi and res != 0 and gap != 0: n += 1; w += (res > 0) == (gap > 0)
        out.append(dict(lo=lo, hi=hi, w=w, n=n))
    return out

# ---- 자동 보정 (경기 전 모델) ----
cal = load(CALF, None) or {"dT": 0.0, "kM": 1.0, "dM": 0.0, "updated": None}
clog = load(CLOG, []) or []
today = now_kst().strftime("%Y-%m-%d"); status = None
raw = [r for r in log if not r.get("calib")]   # 보정 전 원래 예측만으로 맞춘다
if len(raw) >= 40 and cal.get("checked") != today:
    cut = int(len(raw) * 0.7); tr, te = raw[:cut], raw[cut:]
    def fitp(rows):
        dT = float(np.mean([(r["fh"] + r["fa"]) - r["t"] for r in rows]))
        X = np.array([r["m"] for r in rows]); Y = np.array([r["fh"] - r["fa"] for r in rows]); kM, dM = np.polyfit(X, Y, 1)
        return dict(dT=round(dT, 2), kM=round(float(min(1.3, max(0.7, kM))), 3), dM=round(float(max(-3, min(3, dM))), 2))
    c = fitp(tr)
    mc, tc = mae(te, cal["kM"], cal["dM"], cal["dT"]); mn, tn = mae(te, c["kM"], c["dM"], c["dT"])
    ahc, ouc = side_hits(te, cal["kM"], cal["dM"], cal["dT"]); ahn, oun = side_hits(te, c["kM"], c["dM"], c["dT"])
    ok = mn + tn <= mc + tc and (rate(ahn) or 0) >= (rate(ahc) or 0) - 1e-9 and (rate(oun) or 0) >= (rate(ouc) or 0) - 1e-9
    entry = dict(date=today, n=len(raw), test_n=len(te), cur=dict(mae_m=round(mc, 2), mae_t=round(tc, 2), ah=rate(ahc), ou=rate(ouc)),
                 new=dict(mae_m=round(mn, 2), mae_t=round(tn, 2), ah=rate(ahn), ou=rate(oun), **c), adopted=bool(ok))
    if ok:
        full = fitp(raw); cal.update(full, updated=today); entry["params"] = full
    cal["checked"] = today; cal["last"] = entry; clog.append(entry)
    save(CALF, cal); save(CLOG, clog[-120:])
    status = entry

ah, ou = side_hits(log); m_mae, t_mae = mae(log) if log else (None, None)
recent = log[-50:]; rah, rou = side_hits(recent)
warn = []
if len(recent) >= 30:
    if (rate(rah) or 1) < 0.5: warn.append(f"최근 {len(recent)}경기 핸디 적중률 {rate(rah):.1%} — 50% 미만")
    if (rate(rou) or 1) < 0.5: warn.append(f"최근 {len(recent)}경기 언오버 적중률 {rate(rou):.1%} — 50% 미만")
    b = float(np.mean([(r["fh"] + r["fa"]) - r["t"] for r in recent]))
    if abs(b) >= 3: warn.append(f"최근 총점 편향 {b:+.1f}점 (실제 − 모델)")
report = dict(updated=now_kst().strftime("%Y-%m-%d %H:%M"), n=len(log), ah=dict(w=ah[0], n=ah[1]), ou=dict(w=ou[0], n=ou[1]),
              recent=dict(n=len(recent), ah=dict(w=rah[0], n=rah[1]), ou=dict(w=rou[0], n=rou[1])),
              mae_m=round(m_mae, 2) if log else None, mae_t=round(t_mae, 2) if log else None,
              bias_t=round(float(np.mean([(r["fh"] + r["fa"]) - r["t"] for r in log])), 2) if log else None,
              bias_m=round(float(np.mean([(r["fh"] - r["fa"]) - r["m"] for r in log])), 2) if log else None,
              b_ah=buckets(log, "ah"), b_ou=buckets(log, "ou"), calib=cal, calib_log=clog[-10:], warn=warn,
              games=[dict(date=r["date"], g=f"{r['away']}@{r['home']}", m=r["m"], t=r["t"], hv=r["hv"], tv=r["tv"], f=f"{r['fa']}-{r['fh']}",
                          ah=None if r["hv"] is None or (r["fh"] - r["fa"] + r["hv"]) == 0 else ((r["fh"] - r["fa"] + r["hv"]) > 0) == ((r["m"] + r["hv"]) > 0),
                          ou=None if r["tv"] is None or (r["fh"] + r["fa"]) == r["tv"] else ((r["fh"] + r["fa"]) > r["tv"]) == (r["t"] > r["tv"])) for r in log[-40:]][::-1])
BT = load(os.path.join(MODEL, "bt", "bt_log.json"), []) or []
if BT:
    bah, bou = side_hits(BT); bm, bt_ = mae(BT)
    report["bt"] = dict(n=len(BT), first=BT[0]["date"], last=BT[-1]["date"], ah=dict(w=bah[0], n=bah[1]), ou=dict(w=bou[0], n=bou[1]), mae_m=round(bm, 2), mae_t=round(bt_, 2),
                        line_mae_m=round(float(np.mean([abs(r["fh"] - r["fa"] + r["hv"]) for r in BT])), 2), line_mae_t=round(float(np.mean([abs(r["fh"] + r["fa"] - r["tv"]) for r in BT])), 2),
                        bias_t=round(float(np.mean([(r["fh"] + r["fa"]) - r["t"] for r in BT])), 2), b_ah=buckets(BT, "ah"), b_ou=buckets(BT, "ou"))
report["upgrades"] = (load(os.path.join(MODEL, "upgrade_log.json"), []) or [])[-6:]
save(os.path.join(DATA, "model_report.json"), report)
# ---- 픽 규칙 채점: 핸디·언오버 모두 모델 확률이 높은 쪽 (보정 전 확률). 이전 규칙(낮은 쪽, pick.rule 없음)으로 확정된 픽은 따로 센다 ----
BK = [(0, 0.5), (0.5, 1), (1, 2), (2, 3), (3, 5), (5, 99)]
def pk_rows(rows):
    out = []
    for r in rows:
        pk = r.get("pick")
        if not pk: continue
        am, at = r["fh"] - r["fa"], r["fh"] + r["fa"]; e = dict(date=r["date"], rule=pk.get("rule") or "lo", g=f"{r['away']}@{r['home']}", f=f"{r['fa']}-{r['fh']}")
        a = pk.get("ah")
        if a: res = am + a["hv"]; e["ah"] = dict(side=a["side"], line=a["line"], p=a["p"], gap=a["gap"], w=None if res == 0 else (res > 0) == (a["side"] == "h"))
        o = pk.get("ou")
        if o: res = at - o["tv"]; e["ou"] = dict(side=o["side"], tv=o["tv"], p=o["p"], gap=o["gap"], w=None if res == 0 else (res > 0) == (o["side"] == "o"), warn=o.get("warn"))
        if o and o.get("sel"): e["ou"]["tier"] = o["sel"].get("tier")
        if a and "rec" in a: e["ah"]["rec"] = a["rec"]; e["ah"]["nsup"] = a.get("nsup")
        if a and a.get("comfy"): e["ah"]["comfy"] = True
        if a and a.get("sel"): e["ah"]["sel"] = a["sel"]["score"]; e["ah"]["tier"] = a["sel"].get("tier")
        if pk.get("risk"): e["risk"] = pk["risk"].get("lv")
        dg = pk.get("dog")
        if dg: e["dog"] = dict(side=dg["side"], odd=dg.get("odd"), w=(am > 0) == (dg["side"] == "h") if am != 0 else None)   # 역배: 언더독 일반승
        nw = pk.get("now") or {}
        for k in ("ah", "ou"):   # 바뀜: 확정 뒤 근거(라인·결장 변동)가 있어 반대쪽이 된 픽 → 바뀐 픽도 따로 채점
            if (nw.get("chg_" + k) or nw.get("pass_" + k)) and e.get(k) and e[k]["w"] is not None:
                e["pass_" + k] = True; e["now_" + k + "_w"] = not e[k]["w"]; e["now_" + k + "_rec"] = bool((nw.get(k) or {}).get("rec"))
        out.append(e)
    return out
def pk_sum(es, key):
    w = n = 0
    for e in es:
        x = e.get(key)
        if x and x["w"] is not None: n += 1; w += bool(x["w"])
    return dict(w=w, n=n)
def pk_buckets(es, key):
    out = []
    for lo, hi in BK:
        w = n = 0
        for e in es:
            x = e.get(key)
            if x and x["w"] is not None and lo <= abs(x["gap"]) < hi: n += 1; w += bool(x["w"])
        out.append(dict(lo=lo, hi=hi, w=w, n=n))
    return out
from build_rules import ah_rule as _ah_rule
CUR_RULE = "all2"   # 지금 픽 규칙: 핸디 = 종합 픽 모델(pickall) 높은 쪽, 언오버 = 시뮬 최종 예상 총점 vs 라인(성적 페이지 방식), 언오버 = 픽 모델 높은 쪽
PE_ALL = pk_rows(log); PE = [e for e in PE_ALL if e["rule"] == CUR_RULE]; PO = [e for e in PE_ALL if e["rule"] != CUR_RULE]
def tag_sum(es):   # 추천·주의·민감·패스별 성적
    f = lambda L, k="ah": pk_sum(L, k)
    T = [e for e in es if e.get("ah") and "rec" in e["ah"]]
    return dict(n=len(T), rec=f([e for e in T if e["ah"].get("rec")]), norec=f([e for e in T if not e["ah"].get("rec")]),
                risk={lv: f([e for e in T if e.get("risk") == lv]) for lv in ("무관", "주의", "민감")},
                ou_warn=f([e for e in es if e.get("ou") and e["ou"].get("warn")], "ou"), ou_ok=f([e for e in es if e.get("ou") and e["ou"].get("warn") is False], "ou"),
                pass_ah=dict(first=f([e for e in es if e.get("pass_ah")]), now=dict(w=sum(1 for e in es if e.get("pass_ah") and e.get("now_ah_w")), n=sum(1 for e in es if e.get("pass_ah")))),
                chg_rec=dict(w=sum(1 for e in es if e.get("pass_ah") and e.get("now_ah_rec") and e.get("now_ah_w")), n=sum(1 for e in es if e.get("pass_ah") and e.get("now_ah_rec"))),
                comfy=f([e for e in es if e.get("ah") and e["ah"].get("comfy")]),
                sel={k: f([e for e in es if e.get("ah") and "sel" in e["ah"] and c(e["ah"]["sel"])]) for k, c in
                     (("s2", lambda v: v >= 2), ("s1", lambda v: v == 1), ("s0", lambda v: v == 0), ("sm", lambda v: v <= -1))},
                tier={k: f([e for e in es if e.get("ah") and e["ah"].get("tier") == k]) for k in ("pick", "mid", "avoid")},
                ou_tier={k: f([e for e in es if e.get("ou") and e["ou"].get("tier") == k], "ou") for k in ("pick", "mid", "avoid")},
                dog=dict(w=sum(1 for e in es if e.get("dog") and e["dog"]["w"]), n=sum(1 for e in es if e.get("dog") and e["dog"]["w"] is not None),
                         ret=round(sum(((e["dog"]["odd"] or 0) - 1 if e["dog"]["w"] else -1) for e in es if e.get("dog") and e["dog"]["w"] is not None), 2)),
                pass_ou=dict(first=f([e for e in es if e.get("pass_ou")], "ou"), now=dict(w=sum(1 for e in es if e.get("pass_ou") and e.get("now_ou_w")), n=sum(1 for e in es if e.get("pass_ou")))))
report["pk_tags"] = tag_sum(PE_ALL)
report["pk"] = dict(since=min([e["date"] for e in PE], default=None), n=len(PE), ah=pk_sum(PE, "ah"), ou=pk_sum(PE, "ou"), b_ah=pk_buckets(PE, "ah"), b_ou=pk_buckets(PE, "ou"), games=PE[-30:][::-1])
report["pk_old"] = dict(rule="이전 규칙", n=len(PO), ah=pk_sum(PO, "ah"), ou=pk_sum(PO, "ou"), games=PO[-30:][::-1])
# 백테스트(172경기)로 같은 규칙(높은 쪽)을 돌린 기록
if BT:
    be = []
    for r in BT:
        if r.get("p_ah") is None or r.get("p_ou") is None: continue
        am, at = r["fh"] - r["fa"], r["fh"] + r["fa"]; e = {}
        if r["p_ah"] != 0.5:
            side = _ah_rule(r["p_ah"], r["m"] + r["hv"])[0]; res = am + r["hv"]   # 지금 규칙과 같게
            e["ah"] = dict(gap=r["m"] + r["hv"], w=None if res == 0 else (res > 0) == (side == "h"))
        if r["p_ou"] != 0.5:
            side = "o" if r["p_ou"] > 0.5 else "u"; res = at - r["tv"]
            e["ou"] = dict(gap=r["t"] - r["tv"], w=None if res == 0 else (res > 0) == (side == "o"))
        be.append(e)
    report["pk_bt"] = dict(n=len(be), ah=pk_sum(be, "ah"), ou=pk_sum(be, "ou"), b_ah=pk_buckets(be, "ah"), b_ou=pk_buckets(be, "ou"))
# ---- 총평 픽(분석가 눈) vs 모델 픽: 같은 경기끼리 비교 ----
EYEF = os.path.join(MODEL, "eye_log.json"); EL = load(EYEF, {}) or {}
TM = load(os.path.join(MODEL, "talk_manual.json"), {}) or {}
for r in log:
    k = f"{r['date']}|{r['id']}"
    ey = ((TM.get(r["date"]) or {}).get("eye") or {}).get(r["id"])
    if not ey or k in EL or (ey.get("fixed") is not True and r["date"] < "2027-01-01"): continue   # 2027-01-01부터는 경기가 시작되면 올라와 있던 픽을 확정으로 보고 모두 채점한다(사용자 승인). 그 전 날짜는 확정된 픽만
    am, at = r["fh"] - r["fa"], r["fh"] + r["fa"]; pk = r.get("pick") or {}; x = dict(date=r["date"], id=r["id"], g=f"{r['away']}@{r['home']}", f=f"{r['fa']}-{r['fh']}", kind=ey.get("kind"))
    a = ey.get("ah")
    if a and a.get("hv") is not None:
        res = am + a["hv"]; x["ah"] = dict(side=a["side"], hv=a["hv"], w=None if res == 0 else (res > 0) == (a["side"] == "h"), cov=None if res == 0 else ("h" if res > 0 else "a"))
    o = ey.get("ou")
    if o and o.get("tv") is not None:
        res = at - o["tv"]; x["ou"] = dict(side=o["side"], tv=o["tv"], w=None if res == 0 else (res > 0) == (o["side"] == "o"), cov=None if res == 0 else ("o" if res > 0 else "u"))
    m = ey.get("ml")   # 일반승(분석이 메리트 보고 고른 쪽, 확정 때 배당)
    if m and m.get("side") and m.get("odd") and am != 0:
        w = (am > 0) == (m["side"] == "h"); x["ml"] = dict(side=m["side"], odd=m["odd"], w=w, pl=round(m["odd"] - 1, 2) if w else -1.0, dog=m["odd"] >= 2.0)
    x["items"] = [[i.get("k"), i.get("fav")] for i in ey.get("items") or []]
    x["ou_items"] = [[i.get("k"), i.get("fav")] for i in ey.get("ou_items") or []]
    ma, mo = pk.get("ah"), pk.get("ou")
    if ma: res = am + ma["hv"]; x["m_ah"] = dict(side=ma["side"], hv=ma["hv"], w=None if res == 0 else (res > 0) == (ma["side"] == "h"))
    if mo: res = at - mo["tv"]; x["m_ou"] = dict(side=mo["side"], tv=mo["tv"], w=None if res == 0 else (res > 0) == (mo["side"] == "o"))
    EL[k] = x
save(EYEF, EL)
try:
    import record; record.build()   # 사이트 기록 화면
except Exception as e: print("기록 화면 자료 실패:", repr(e))
def eye_sum(L):
    def s(es, k):
        es = [e for e in es if e.get(k) and e[k]["w"] is not None]; return dict(w=sum(bool(e[k]["w"]) for e in es), n=len(es))
    out = dict(n=len(L))
    for k, mk in (("ah", "m_ah"), ("ou", "m_ou")):
        both = [e for e in L if e.get(k) and e.get(mk)]
        same = [e for e in both if e[k]["side"] == e[mk]["side"]]; diff = [e for e in both if e[k]["side"] != e[mk]["side"]]
        out[k] = dict(eye=s(both, k), model=s(both, mk), same=s(same, k), diff_eye=s(diff, k), diff_model=s(diff, mk), n_diff=len(diff))
    out["kind"] = {kd: s([e for e in L if e.get("kind") == kd], "ah") for kd in ("그림", "뒤집기")}
    def mls(es):
        es = [e for e in es if e.get("ml")]; return dict(w=sum(e["ml"]["w"] for e in es), n=len(es), pl=round(sum(e["ml"]["pl"] for e in es), 2))
    out["ml"] = dict(all=mls(L), dog=mls([e for e in L if (e.get("ml") or {}).get("dog")]), fav=mls([e for e in L if e.get("ml") and not e["ml"]["dog"]]))
    it = {}
    for e, key, ik in [(e, "ah", "items") for e in L] + [(e, "ou", "ou_items") for e in L]:
        cov = (e.get(key) or {}).get("cov")
        if not cov: continue
        for kk, fav in e.get(ik) or []:
            if fav not in ("h", "a", "o", "u"): continue
            d = it.setdefault(f"{'핸디' if key == 'ah' else '언오버'} · {kk}", dict(w=0, n=0)); d["n"] += 1; d["w"] += fav == cov
    out["items"] = it
    return out
EV = sorted(EL.values(), key=lambda e: (e["date"], e["id"]))
report["eye"] = dict(since=EV[0]["date"] if EV else None, **eye_sum(EV), games=EV[-30:][::-1])
try:
    import pickml; report["pk_ml"] = pickml.report()
    import pickall; report["pk_all"] = pickall.report()
except Exception as e: print("pickml 검증 기록 실패:", repr(e))
save(os.path.join(DATA, "model_report.json"), report)
print(f"grade: +{added}경기 기록 (누적 {len(log)}) · 핸디 {ah[0]}/{ah[1]} · 언오버 {ou[0]}/{ou[1]}" + (f" · 보정 {'채택' if status['adopted'] else '보류'}" if status else ""))
