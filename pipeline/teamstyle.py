"""팀 성향(공격·수비 스타일)과 상성 재료 → model/teamstyle.json
재료: model/backfill/pbp_agg.json(경기 기록 집계) + docs 박스스코어(공격 횟수·리바운드).
순위는 30팀 중(1 = 그 지표가 가장 높음/많음). 꼬리표는 상위·하위 8팀 기준. 상성 문장은 build.py 가 만든다."""
import json, os, glob
from collections import defaultdict
from common import MODEL, BACK, load, save, now_kst

AGG = load(os.path.join(BACK, "pbp_agg.json"), {}) or {}
DOC = {}
for f in glob.glob(os.path.join(BACK, "docs/*.json")):
    d = json.load(open(f))
    if d.get("eid"): DOC[str(d["eid"])] = d

def blank(): return defaultdict(float)
def collect(rows):
    S = blank(); n = 0; qm = [0.0] * 4; qt = [0.0] * 4
    for eid, me, op in rows:
        a, o = AGG[eid]["teams"][me], AGG[eid]["teams"][op]; d = DOC.get(eid) or {}; ts = d.get("ts") or {}
        n += 1
        for z in ("rim", "short", "mid", "3"):
            S["fga_" + z] += a["fga"][z]; S["fgm_" + z] += a["fgm"][z]; S["ofga_" + z] += o["fga"][z]; S["ofgm_" + z] += o["fgm"][z]
        for k in ("ast3", "astrim", "ast2", "drv_a", "drv_m", "cut_m", "pb_a", "pb_m", "pu3_a", "pu3_m", "tr_a", "tr_pts", "tov", "tov_live", "stl", "late_tov", "fta"):
            S[k] += a[k]; S["o" + k] += o[k]
        if a.get("cl"): S["cl_n"] += 1; S["cl_m"] += a["cl_pts"] - a["cl_opp"]
        for i in range(4): qm[i] += a["q_pts"][i] - o["q_pts"][i]; qt[i] += a["q_tov"][i]
        if ts.get(me) and ts.get(op):
            S["poss"] += ts[me].get("poss") or 0; S["oreb"] += ts[me].get("oreb", 0); S["dreb"] += ts[me].get("dreb", 0)
            S["ooreb"] += ts[op].get("oreb", 0); S["odreb"] += ts[op].get("dreb", 0); S["paint"] += ts[me].get("paint") or 0; S["opaint"] += ts[op].get("paint") or 0
            S["fb"] += ts[me].get("fb") or 0; S["ofb"] += ts[op].get("fb") or 0
    if not n: return None
    fga = sum(S["fga_" + z] for z in ("rim", "short", "mid", "3")); ofga = sum(S["ofga_" + z] for z in ("rim", "short", "mid", "3"))
    r = lambda a, b, k=3: round(a / b, k) if b else None
    poss = S["poss"] or 1
    return dict(n=n,
        rim=r(S["fga_rim"], fga), rim_fg=r(S["fgm_rim"], S["fga_rim"]), mid=r(S["fga_mid"] + S["fga_short"], fga), three=r(S["fga_3"], fga), three_fg=r(S["fgm_3"], S["fga_3"]),
        ast3=r(S["ast3"], S["fgm_3"]), pu3=r(S["pu3_a"], S["fga_3"]), drive=r(S["drv_a"], fga), drive_fg=r(S["drv_m"], S["drv_a"]), cut=round(S["cut_m"] / n, 1),
        tr=r(S["tr_a"], fga), tr_ppa=r(S["tr_pts"], S["tr_a"], 2), fb=round(S["fb"] / n, 1), pb=round(S["pb_a"] / n, 1), paint=round(S["paint"] / n, 1),
        tov100=round(100 * S["tov"] / poss, 1), live=r(S["tov_live"], S["tov"]), late_tov=round(S["late_tov"] / n, 2), q4tov=r(qt[3], sum(qt)),
        orebp=r(S["oreb"], S["oreb"] + S["odreb"]),
        # 수비 (상대 공격으로 본다)
        stl100=round(100 * S["stl"] / poss, 1), o_rim=r(S["ofga_rim"], ofga), o_rim_fg=r(S["ofgm_rim"], S["ofga_rim"]), o_three=r(S["ofga_3"], ofga), o_three_fg=r(S["ofgm_3"], S["ofga_3"]),
        o_ast3=r(S["oast3"], S["ofgm_3"]), o_tr=r(S["otr_a"], ofga), o_fb=round(S["ofb"] / n, 1), o_pb=round(S["opb_a"] / n, 1), o_orebp=r(S["ooreb"], S["ooreb"] + S["dreb"]),
        o_paint=round(S["opaint"] / n, 1), o_drive_fg=r(S["odrv_m"], S["odrv_a"]),
        q=[round(x / n, 1) for x in qm], cl_n=int(S["cl_n"]), cl_m=round(S["cl_m"] / S["cl_n"], 1) if S["cl_n"] else None)

G = defaultdict(list)
for eid, v in sorted(AGG.items(), key=lambda kv: kv[1]["date"]):
    t = list(v["teams"])
    if len(t) != 2: continue
    G[t[0]].append((eid, t[0], t[1])); G[t[1]].append((eid, t[1], t[0]))
M = {t: collect(rows) for t, rows in G.items()}
L15 = {t: collect(rows[-15:]) for t, rows in G.items()}
KEYS = [k for k, v in next(iter(M.values())).items() if isinstance(v, (int, float)) and k not in ("n", "cl_n")]
RK = {}
for k in KEYS:
    vals = sorted([(M[t][k], t) for t in M if M[t].get(k) is not None], reverse=True)
    for i, (v, t) in enumerate(vals): RK.setdefault(t, {})[k] = i + 1

def pc(x): return f"{x * 100:.0f}%"
def tags(t):
    m, r = M[t], RK[t]; off, de = [], []
    top = lambda k, n=8: r.get(k, 99) <= n; bot = lambda k, n=8: r.get(k, 0) >= 31 - n
    if top("tr"): off.append(f"속공 팀 — 슛의 {pc(m['tr'])}가 공을 뺏거나 수비 리바운드 뒤 8초 안(리그 {r['tr']}위)")
    elif bot("tr"): off.append(f"지공 팀 — 속공 비중 {pc(m['tr'])}로 리그 {r['tr']}위(적은 편)")
    if top("rim"): off.append(f"골밑 공략 — 슛의 {pc(m['rim'])}가 골밑(리그 {r['rim']}위), 골밑 성공률 {pc(m['rim_fg'])}")
    if top("three"): off.append(f"3점 위주 — 슛의 {pc(m['three'])}가 3점(리그 {r['three']}위), 성공률 {pc(m['three_fg'])}")
    if top("ast3"): off.append(f"패스로 만드는 3점 — 3점 성공의 {pc(m['ast3'])}가 어시스트(리그 {r['ast3']}위): 드라이브앤킥·볼 무브먼트로 외곽 찬스를 만드는 팀")
    elif bot("ast3"): off.append(f"3점을 혼자 만들어 쏨 — 어시스트 받은 3점 비중 {pc(m['ast3'])}(리그 {r['ast3']}위)")
    if top("pu3"): off.append(f"풀업·스텝백 3점 의존 — 3점 시도의 {pc(m['pu3'])}(리그 {r['pu3']}위)")
    if top("drive"): off.append(f"돌파 많음 — 슛의 {pc(m['drive'])}가 돌파 마무리(리그 {r['drive']}위), 성공률 {pc(m['drive_fg'])}")
    if top("pb"): off.append(f"공격 리바운드 뒤 풋백 많음 — 경기당 {m['pb']}번(리그 {r['pb']}위)")
    if top("tov100"): off.append(f"턴오버 많음 — 100공격당 {m['tov100']}개(리그 {r['tov100']}위)" + (f", 그중 {pc(m['live'])}가 뺏기는 턴오버라 속공 실점으로 이어짐" if m["live"] and m["live"] >= 0.55 else ""))
    elif bot("tov100"): off.append(f"턴오버 적음 — 100공격당 {m['tov100']}개(리그 {r['tov100']}위)")
    if top("stl100"): de.append(f"앞선부터 뺏는 압박 수비 — 100공격당 스틸 {m['stl100']}개(리그 {r['stl100']}위)")
    elif bot("stl100"): de.append(f"물러서서 지키는 수비 — 스틸 {m['stl100']}개(리그 {r['stl100']}위로 적음)")
    rim_good = bot("o_rim_fg"); rim_bad = top("o_rim_fg"); per_good = bot("o_three_fg"); per_bad = top("o_three_fg") or top("o_ast3")
    if rim_good: de.append(f"골밑 수비 좋음 — 상대 골밑 성공률 {pc(m['o_rim_fg'])}(리그 {31 - r['o_rim_fg']}번째로 낮음)")
    elif rim_bad: de.append(f"골밑 수비 약함 — 상대 골밑 성공률 {pc(m['o_rim_fg'])}(리그 {r['o_rim_fg']}위로 높음)")
    if bot("o_rim"): de.append(f"골밑 진입 자체를 막음 — 상대 슛 중 골밑 {pc(m['o_rim'])}")
    if per_good: de.append(f"외곽 수비 좋음 — 상대 3점 {pc(m['o_three_fg'])}(리그 {31 - r['o_three_fg']}번째로 낮음)")
    elif per_bad: de.append(f"외곽이 헐렁함 — 상대 3점 {pc(m['o_three_fg'])}, 어시스트 받은 3점 허용 {pc(m['o_ast3'])}(패스 한 번에 외곽이 열림)")
    if rim_good and per_bad: de.append("골밑은 단단한데 외곽이 헐렁한 수비 — 드라이브앤킥 팀에 약할 수 있음")
    if top("o_orebp"): de.append(f"박스아웃 약함 — 상대 공격 리바운드 {pc(m['o_orebp'])}(리그 {r['o_orebp']}위로 많이 허용)")
    elif bot("o_orebp"): de.append(f"박스아웃 좋음 — 상대 공격 리바운드 {pc(m['o_orebp'])}만 허용")
    if top("o_tr"): de.append(f"전환 수비 약함 — 상대 슛의 {pc(m['o_tr'])}가 속공(리그 {r['o_tr']}위)")
    q = m["q"]; best = max(range(4), key=lambda i: q[i]); worst = min(range(4), key=lambda i: q[i])
    qtxt = f"쿼터별 평균 득실 {' / '.join(f'{i + 1}Q {q[i]:+.1f}' for i in range(4))} — {best + 1}쿼터가 가장 강하고 {worst + 1}쿼터가 가장 약함"
    if m["cl_n"] >= 3: qtxt += f" · 4쿼터 막판 5분 접전 {m['cl_n']}경기 평균 {m['cl_m']:+.1f}점"
    return off, de, qtxt

out = {}
for t in M:
    off, de, qtxt = tags(t)
    out[t] = dict(m=M[t], l15=L15[t], rk=RK[t], off=off, de=de, q=qtxt)
save(os.path.join(MODEL, "teamstyle.json"), dict(asof=now_kst().strftime("%Y-%m-%d %H:%M"), games=len(AGG), teams=out))
print("teamstyle:", len(out), "팀,", len(AGG), "경기")
