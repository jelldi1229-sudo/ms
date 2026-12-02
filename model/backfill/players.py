"""Player-level profiles from ESPN boxes (docs/*.json) + injuries (dbdocs/rosters_*.json) -> players.json
Per player: g, min, pts, reb, ast, stl, blk, tov, pf, tpm/tpa, fg%, ts%, efg%, usg% (approx), tov% (per own play), ast/tov,
share of team minutes, +/- per game, last-3 form, injury status, auto notes (Korean).
Per team: rotation (top by minutes), team tov%/forced tov%, missing-minutes share from injuries, notes.
Usage: python3 players.py  (run in model/backfill after espn.py)"""
import json, glob, os
boxes = sorted((json.load(open(f)) for f in glob.glob("docs/*.json")), key=lambda b: b["start"])
inj = {}
for f in glob.glob("dbdocs/rosters_*.json"):
    d = json.load(open(f)); inj[d["team"]] = {i["player"]: i for i in d.get("injuries", [])}
P, T = {}, {}
for b in boxes:
    for t in b["teams"]:
        o = b["away"] if t == b["home"] else b["home"]; ts, os_ = b["ts"][t], b["ts"][o]
        tm = T.setdefault(t, {"g": 0, "min": 0, "fga": 0, "fta": 0, "tov": 0, "poss": 0, "otov": 0, "oposs": 0, "tpa": 0, "otpa": 0, "otpm": 0})
        tm["g"] += 1; tm["min"] += sum(p.get("min", 0) for p in b["ps"].get(t, []))
        for k in ("fga", "fta", "tov", "poss", "tpa"): tm[k] += ts.get(k, 0) or 0
        tm["otov"] += os_.get("tov", 0) or 0; tm["oposs"] += os_.get("poss", 0) or 0; tm["otpa"] += os_.get("tpa", 0); tm["otpm"] += os_.get("tpm", 0)
        for p in b["ps"].get(t, []):
            if not p.get("played") or not p.get("min"): continue
            r = P.setdefault(t, {}).setdefault(p["n"], {"name": p["n"], "pos": p.get("pos", ""), "log": []})
            r["log"].append({**{k: p.get(k, 0) for k in ("min", "pts", "reb", "ast", "stl", "blk", "tov", "pf", "tpm", "tpa", "fgm", "fga", "ftm", "fta", "pm", "oreb")},
                             "tfga": ts["fga"], "tfta": ts["fta"], "ttov": ts["tov"], "tmin": sum(x.get("min", 0) for x in b["ps"][t]), "date": b["date"], "starter": p.get("starter")})
def agg(log):
    s = {k: sum(x[k] for x in log) for k in log[0]if k not in ("date", "starter")}; g = len(log)
    plays = s["fga"] + 0.44 * s["fta"] + s["tov"]; tplays = s["tfga"] + 0.44 * s["tfta"] + s["ttov"]
    return {"g": g, "gs": sum(1 for x in log if x["starter"]), **{k: round(s[k] / g, 1) for k in ("min", "pts", "reb", "ast", "stl", "blk", "tov", "pf", "tpm", "tpa", "pm", "oreb")},
            "fg": round(s["fgm"] / s["fga"], 3) if s["fga"] else None, "ts": round(s["pts"] / (2 * (s["fga"] + 0.44 * s["fta"])), 3) if s["fga"] + s["fta"] else None,
            "efg": round((s["fgm"] + 0.5 * s["tpm"]) / s["fga"], 3) if s["fga"] else None, "tp": round(s["tpm"] / s["tpa"], 3) if s["tpa"] else None,
            "ft": round(s["ftm"] / s["fta"], 3) if s["fta"] else None, "usg": round(100 * plays * (s["tmin"] / 5) / (s["min"] * tplays), 1) if s["min"] and tplays else None,
            "tovp": round(100 * s["tov"] / plays, 1) if plays else None, "ast_tov": round(s["ast"] / s["tov"], 2) if s["tov"] else None,
            "r3a": round(s["tpa"] / s["fga"], 3) if s["fga"] else None, "fta_g": round(s["fta"] / g, 1)}
out = {}; ALL = {}
for t, pl in P.items():
    tm = T[t]; rows = []
    for name, r in pl.items():
        a = agg(r["log"]); last = r["log"][-3:]; a3 = agg(last)
        a.update(name=name, pos=r["pos"], share=round(a["min"] * a["g"] / tm["min"] if tm["min"] else 0, 3), share_g=round(a["min"] * tm["g"] / tm["min"], 3) if tm["min"] else 0, tg=tm["g"], last3={k: a3[k] for k in ("min", "pts", "tpm", "tpa", "tov", "ts")},
                 last=r["log"][-1]["date"], status=(inj.get(t, {}).get(name) or {}).get("status"), ret=(inj.get(t, {}).get(name) or {}).get("ret"))
        n = []
        if a["usg"] and a["usg"] >= 27: n.append(f"공격 점유 {a['usg']}% — 팀 공격의 중심")
        if a["tovp"] and a["tovp"] >= 15 and a["min"] >= 18 and (a["usg"] or 0) >= 16: n.append(f"턴오버 비율 {a['tovp']}%(자기 플레이 중) 높음 — 압박 수비에 약점")
        if a["ast_tov"] and a["ast"] >= 4 and a["ast_tov"] >= 3: n.append(f"어시/턴오버 {a['ast_tov']} — 볼 관리 안정")
        if a["r3a"] and a["r3a"] >= 0.55 and a["tpa"] >= 5: n.append(f"야투의 {round(a['r3a']*100)}%가 3점 — 슈팅 편차가 결과를 흔듦")
        if a["ts"] and a["min"] >= 20 and a["ts"] >= 0.63: n.append(f"TS {round(a['ts']*100,1)}% 고효율")
        if a["ts"] and a["min"] >= 20 and a["ts"] <= 0.48: n.append(f"TS {round(a['ts']*100,1)}% 저효율 — 슛 선택·컨디션 확인")
        if a["pf"] >= 3.8: n.append(f"파울 {a['pf']}개/경기 — 파울 트러블 위험")
        if a["g"] >= 3 and a3["pts"] - a["pts"] >= 5: n.append(f"최근 3경기 {a3['pts']}점 상승세")
        if a["g"] >= 3 and a["pts"] - a3["pts"] >= 5: n.append(f"최근 3경기 {a3['pts']}점 하락세")
        if a["status"] and a["status"].lower() != "active": n.append(f"{a['status']}{' · 복귀 '+a['ret'] if a['ret'] else ''}")
        a["notes"] = n; rows.append(a)
    rows.sort(key=lambda x: -x["min"])
    miss = [x for x in rows if (x["status"] or "").lower() == "out"]; day = [x for x in rows if (x["status"] or "").lower() in ("day-to-day", "questionable", "doubtful")]
    team = {"tovp": round(100 * tm["tov"] / tm["poss"], 1) if tm["poss"] else None, "forced": round(100 * tm["otov"] / tm["oposs"], 1) if tm["oposs"] else None,
            "opp3": round(tm["otpm"] / tm["otpa"], 3) if tm["otpa"] else None,
            # opponent 3P% is mostly noise early: regress toward league .360 with 750 attempts (~20 games) of prior
            "opp3_reg": round((tm["otpm"] + 0.36 * 750) / (tm["otpa"] + 750), 3), "opp3pa": round(tm["otpa"] / tm["g"], 1) if tm["g"] else None,
            "g": tm["g"], "poss_g": round(tm["poss"] / tm["g"], 1) if tm["g"] else None,
            "miss_share": round(sum(x.get("share_g") or x["share"] for x in miss), 3), "miss": [x["name"] for x in miss], "gtd": [x["name"] for x in day],
            "top_usg": max(rows, key=lambda x: (x["usg"] or 0) * (x["min"] >= 20))["name"] if rows else None}
    out[t] = {"team": team, "players": rows[:10]}; ALL[t] = rows   # 11/6: 결장 보정(DPM)은 상위 10명 밖 선수도 봐야 함 → players_all.json
# league ranks for team tov / forced
for k in ("tovp", "forced", "opp3pa"):
    order = sorted(out, key=lambda t: out[t]["team"][k] or 0, reverse=(k in ("forced", "opp3pa")))
    for i, t in enumerate(order): out[t]["team"][k + "_rk"] = i + 1
def matchup(a, h):
    """Korean matchup notes for a game (away a, home h)."""
    N = []
    for x, y in ((a, h), (h, a)):
        X, Y = out.get(x), out.get(y)
        if not X or not Y: continue
        tx, ty = X["team"], Y["team"]
        if tx["tovp_rk"] >= 20 and ty["forced_rk"] <= 10: N.append(f"{x} 턴오버 많은 팀(포세션당 {tx['tovp']}%, 리그 {tx['tovp_rk']}위) vs {y} 턴오버 유발 {ty['forced_rk']}위 — {y} 속공·마진 쪽에 유리")
        if tx["miss_share"] >= 0.12: N.append(f"{x} 결장 선수({', '.join(tx['miss'])})가 팀 출전시간의 {round(tx['miss_share']*100)}% — 로테이션 공백 반영 필요")
        if tx["gtd"]: N.append(f"{x} 출전 불투명: {', '.join(tx['gtd'])}")
        u = next((p for p in X["players"] if p["name"] == tx["top_usg"]), None)
        if u and u["tovp"] and u["tovp"] >= 13 and ty["forced_rk"] <= 10: N.append(f"{x} 주 공격수 {u['name']}(공격 점유 {u['usg']}%, 턴오버 비율 {u['tovp']}%)가 {y}의 압박 수비를 만남")
        sh = [p for p in X["players"] if p["tpa"] >= 5 and p["min"] >= 20]
        # perimeter D judged by 3PA ALLOWED (stable, scheme-driven); 3P% allowed shown regressed (luck-heavy)
        if sh and ty.get("opp3pa_rk") and ty["opp3pa_rk"] <= 8: N.append(f"{y} 경기당 3점 시도 {ty['opp3pa']}개 허용(많이 내준 순 {ty['opp3pa_rk']}위) — {x} 슈터 {', '.join(p['name'] for p in sh[:2])} 슛 기회 늘어남 (허용 3점% {round(ty['opp3']*100,1)}%는 표본이 작아 운 비중 큼, 보정치 {round(ty['opp3_reg']*100,1)}%)")
        if sh and ty.get("opp3pa_rk") and ty["opp3pa_rk"] >= len(out) - 7: N.append(f"{y} 3점 시도 자체를 적게 허용(경기당 {ty['opp3pa']}개, 적게 내준 순 {len(out)+1-ty['opp3pa_rk']}위) — {x} 3점 의존 공격엔 불리")
    return N
for t in out: out[t]["team"]["name"] = t
json.dump(out, open("players.json", "w"), ensure_ascii=False)
json.dump(ALL, open("players_all.json", "w"), ensure_ascii=False)
if os.path.exists("../slate.json"):
    sl = json.load(open("../slate.json")); M = {g["away"] + g["home"]: matchup(g["away"], g["home"]) for g in sl["games"]}
    json.dump(M, open("matchups.json", "w"), ensure_ascii=False); print("matchups", {k: len(v) for k, v in M.items()})
print(len(out), "teams;", {t: out[t]["team"]["miss"] for t in list(out)[:3]})
