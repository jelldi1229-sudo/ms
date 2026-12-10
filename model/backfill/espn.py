"""ESPN -> data-center docs (boxes with full player lines incl. minutes, rosters/season stats, injuries, schedule+odds, standings).
Usage: python3 espn.py [--from 2026-10-20] [--days-ahead 7]
Needs site.api.espn.com reachable (allowed domain). Writes dbdocs/*.json + writes_espn_<n>.json (<=50 per batch, if_version filled
from versions.json = {"collection/doc": version} if present; run ArtifactData list first and save versions there)."""
import json, os, sys, glob, urllib.request, datetime as dt, time
B = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
AB = {"UTAH": "UTA", "NY": "NYK", "GS": "GSW", "SA": "SAS", "NO": "NOP", "WSH": "WAS"}
ab = lambda x: AB.get(x, x)
CACHE = "espn_cache"; os.makedirs(CACHE, exist_ok=True); os.makedirs("dbdocs", exist_ok=True); os.makedirs("docs", exist_ok=True)
def get(url, key=None, fresh=False):
    fn = f"{CACHE}/{key}.json" if key else None
    if fn and not fresh and os.path.exists(fn): return json.load(open(fn))
    for _try in range(4):   # matchboard: 일시 오류 재시도
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)); break
        except Exception:
            if _try == 3: raise
            time.sleep(2 + 3 * _try)
    if fn: json.dump(d, open(fn, "w"))
    return d
args = sys.argv[1:]; opt = lambda k, v: args[args.index(k) + 1] if k in args else v
start = dt.date.fromisoformat(opt("--from", "2026-10-20")); ahead = int(opt("--days-ahead", "7"))
today_us = (dt.datetime.utcnow() - dt.timedelta(hours=5)).date()
# existing feed ids (keep doc ids stable): key = HOME|AWAY|KSTdate
old = {}
if os.path.exists("closed.txt"):
    for l in open("closed.txt"):
        gid, st, h, a = l.split()[:4]
        old[f"{h}|{a}|{st[:10]}"] = gid
def fnum(x):
    try: return float(str(x).lstrip("ou").replace("+", ""))
    except: return None
def lines(o):
    """DK open/close (close = current before tip) spread (HOME line) + total + moneyline, from scoreboard odds or summary pickcenter."""
    if not o: return None
    ps, tt, ml = o.get("pointSpread") or {}, o.get("total") or {}, o.get("moneyline") or {}
    r = {}
    for k in ("open", "close"):
        sp = fnum(((ps.get("home") or {}).get(k) or {}).get("line")); to = fnum(((tt.get("over") or {}).get(k) or {}).get("line"))
        if sp is not None or to is not None: r[k] = {"spread": sp, "total": to}
    if "close" not in r and (o.get("spread") is not None or o.get("overUnder") is not None): r["close"] = {"spread": o.get("spread"), "total": o.get("overUnder")}
    # 11/3: ESPN 이 시가 핸디 부호를 뒤집어 주는 경우(DAL@SAS 시가 +12.5 / 마감 −12.5) — 크기 같고 부호만 반대, |핸디|≥3 이면 시가 부호를 마감에 맞춤
    if r.get("open", {}).get("spread") is not None and r.get("close", {}).get("spread") is not None:
        o_, c_ = r["open"]["spread"], r["close"]["spread"]
        if o_ * c_ < 0 and abs(abs(o_) - abs(c_)) <= 1.0 and abs(c_) >= 3: r["open"]["spread"] = -o_
    m = {s: fnum(((ml.get(s) or {}).get("close") or {}).get("odds")) for s in ("home", "away")}
    if any(v is not None for v in m.values()): r["ml"] = m
    mo = {s: fnum(((ml.get(s) or {}).get("open") or {}).get("odds")) for s in ("home", "away")}   # matchboard: 머니라인 개장값(이동 표시용)
    if any(v is not None for v in mo.values()): r["ml_open"] = mo
    return r or None
def kst(iso): return (dt.datetime.fromisoformat(iso.replace("Z", "+00:00")) + dt.timedelta(hours=9))
finals, upcoming = [], []
d = start
while d <= today_us + dt.timedelta(days=ahead):
    ds = d.strftime("%Y%m%d"); past = d < today_us
    sb = get(f"{B}/scoreboard?dates={ds}", f"sb_{ds}" if past else None, fresh=not past)
    # matchboard 12/10: 지난 날짜라도 저장본에 안 끝난 경기가 있으면(자정 넘어 끝난 경기) 다시 받는다 — 안 그러면 결과가 영영 안 들어옴
    if past and any(e["status"]["type"]["state"] != "post" and e["status"]["type"]["name"] not in ("STATUS_POSTPONED", "STATUS_CANCELED") for e in sb.get("events", [])):
        sb = get(f"{B}/scoreboard?dates={ds}", f"sb_{ds}", fresh=True)
    for e in sb.get("events", []):
        c = e["competitions"][0]; T = {x["homeAway"]: x for x in c["competitors"]}
        g = {"eid": e["id"], "start": e["date"], "home": ab(T["home"]["team"]["abbreviation"]), "away": ab(T["away"]["team"]["abbreviation"]),
             "state": e["status"]["type"]["state"], "name": e["status"]["type"]["name"]}
        if g["state"] == "post": g["hs"], g["as"] = int(T["home"]["score"]), int(T["away"]["score"]); finals.append(g)
        else:
            o = (c.get("odds") or [{}])[0]
            g["odds"] = {"details": o.get("details"), "total": o.get("overUnder"), "spread": o.get("spread"), "provider": (o.get("provider") or {}).get("name")} if o else None
            g["lines"] = lines(o)
            upcoming.append(g)
    d += dt.timedelta(days=1)
# boxes
def split(v):
    try: a, b = v.split("-"); return int(a), int(b)
    except: return 0, 0
boxes = []
for g in finals:
    sm = get(f"{B}/summary?event={g['eid']}", f"sum_{g['eid']}")
    bx = sm["boxscore"]; h, a = g["home"], g["away"]
    st_utc = g["start"].replace("Z", "")[:16]
    gid = old.get(f"{h}|{a}|{st_utc[:10]}") or old.get(f"{h}|{a}|{(dt.date.fromisoformat(st_utc[:10]) - dt.timedelta(days=1)).isoformat()}") or "e" + g["eid"]
    comp = sm["header"]["competitions"][0]; per = {}
    for x in comp["competitors"]:
        t = ab(x["team"]["abbreviation"])
        for i, ls in enumerate(x.get("linescores", []), 1): per.setdefault(str(i), {})[t] = int(float(ls["displayValue"]))
    ts, ps = {}, {}
    for P in bx["players"]:
        t = ab(P["team"]["abbreviation"]); S = P["statistics"][0]; names = S.get("names") or S.get("labels"); L = []
        for at in S["athletes"]:
            v = dict(zip(names, at.get("stats") or [])); played = bool(at.get("stats")) and not at.get("didNotPlay") and v.get("MIN") not in (None, "", "0", "--")
            fgm, fga = split(v.get("FG", "0-0")); tpm, tpa = split(v.get("3PT", "0-0")); ftm, fta = split(v.get("FT", "0-0"))
            n = lambda k: int(str(v.get(k, "0")).replace("+", "") or 0) if str(v.get(k, "0")).lstrip("+-").isdigit() else 0
            L.append({"n": at["athlete"]["displayName"], "pos": (at["athlete"].get("position") or {}).get("abbreviation", ""), "starter": bool(at.get("starter")),
                      "played": played, "dnp": at.get("reason") or "", "min": n("MIN"), "pts": n("PTS"), "reb": n("REB"), "ast": n("AST"), "tpm": tpm, "tpa": tpa,
                      "fgm": fgm, "fga": fga, "ftm": ftm, "fta": fta, "pf": n("PF"), "pm": n("+/-"), "tov": n("TO"), "stl": n("STL"), "blk": n("BLK"), "oreb": n("OREB")})
        ps[t] = L
    for TT in bx["teams"]:
        t = ab(TT["team"]["abbreviation"]); s = {x["name"]: x["displayValue"] for x in TT["statistics"]}
        fgm, fga = split(s.get("fieldGoalsMade-fieldGoalsAttempted", "0-0")); tpm, tpa = split(s.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted", "0-0"))
        ftm, fta = split(s.get("freeThrowsMade-freeThrowsAttempted", "0-0")); i = lambda k: int(float(s.get(k, 0) or 0))
        ts[t] = {"pts": g["hs"] if t == h else g["as"], "fgm": fgm, "fga": fga, "tpm": tpm, "tpa": tpa, "ftm": ftm, "fta": fta, "oreb": i("offensiveRebounds"),
                 "dreb": i("defensiveRebounds"), "tov": i("totalTurnovers") or i("turnovers"), "pf": i("fouls"), "paint": i("pointsInPaint"), "fb": i("fastBreakPoints"),
                 "ast": i("assists"), "bench": sum(p["pts"] for p in ps.get(t, []) if not p["starter"])}
    po = lambda x: x["fga"] + 0.44 * x["fta"] - x["oreb"] + x["tov"]
    pv = round((po(ts[h]) + po(ts[a])) / 2)
    prev = json.load(open(f"docs/{gid}.json")) if os.path.exists(f"docs/{gid}.json") else None
    for t in (h, a): ts[t]["poss"] = (prev or {}).get("ts", {}).get(t, {}).get("poss") or pv
    doc = {"id": gid, "eid": g["eid"], "date": kst(g["start"]).strftime("%Y-%m-%d"), "start": g["start"], "home": h, "away": a, "score": {h: g["hs"], a: g["as"]},
           "periods": per, "status": "closed", "ts": ts, "ps": ps, "teams": [h, a], "src": "ESPN", "lines": lines((sm.get("pickcenter") or [None])[0])}
    json.dump(doc, open(f"docs/{gid}.json", "w"), ensure_ascii=False); boxes.append(doc)
# closed.txt (keeps ids) + upcoming.txt
with open("closed.txt", "w") as f:
    for b in sorted(boxes, key=lambda x: x["start"]): f.write(f"{b['id']} {b['start'].replace('Z','')[:16]} {b['home']} {b['away']} {b['score'][b['home']]} {b['score'][b['away']]}\n")
# rosters = season per-game from full boxes
agg = {}
for b in boxes:
    for t, L in b["ps"].items():
        for p in L:
            if not p["played"]: continue
            r = agg.setdefault(t, {}).setdefault(p["n"], {"name": p["n"], "pos": p["pos"], "g": 0, "gs": 0, **{k: 0 for k in ("min", "pts", "reb", "ast", "stl", "blk", "tov", "pf", "tpm", "tpa", "fgm", "fga", "ftm", "fta", "pm")}, "last": None})
            r["g"] += 1; r["gs"] += p["starter"]; r["last"] = max(r["last"] or "", b["date"])
            for k in ("min", "pts", "reb", "ast", "stl", "blk", "tov", "pf", "tpm", "tpa", "fgm", "fga", "ftm", "fta", "pm"): r[k] += p[k]
inj = get(f"{B}/injuries", None, fresh=True); INJ = {}
NAMEAB = {}
for b in boxes:
    pass
tn = {}  # team display name -> abbr via scoreboard summaries
for fn in glob.glob(f"{CACHE}/sum_*.json"):
    s = json.load(open(fn))
    for x in s["header"]["competitions"][0]["competitors"]: tn[x["team"]["displayName"]] = ab(x["team"]["abbreviation"])
for T in inj.get("injuries", []):
    t = tn.get(T.get("displayName"))
    if not t: continue
    INJ[t] = [{"player": i["athlete"]["displayName"], "status": i.get("status", ""), "note": (i.get("shortComment") or "")[:160],
               "ret": (i.get("details") or {}).get("returnDate")} for i in T.get("injuries", [])]
now = dt.datetime.now(dt.timezone.utc).isoformat(); asof = (dt.datetime.utcnow() + dt.timedelta(hours=9)).strftime("%Y-%m-%d %H:%M KST")
W = []
def put(coll, did, doc):
    fn = os.path.abspath(f"dbdocs/{coll}_{did}.json"); json.dump(doc, open(fn, "w"), ensure_ascii=False); W.append({"op": "set", "collection": coll, "doc_id": did, "file_path": fn})
for b in boxes: W.append({"op": "set", "collection": "boxes", "doc_id": b["id"], "file_path": os.path.abspath(f"docs/{b['id']}.json")})
teams = sorted({t for b in boxes for t in b["teams"]} | set(INJ))
for t in teams:
    P = []
    for r in agg.get(t, {}).values():
        g = r["g"]; P.append({"name": r["name"], "pos": r["pos"], "g": g, "gs": r["gs"], "min": round(r["min"] / g, 1), "pts": round(r["pts"] / g, 1), "reb": round(r["reb"] / g, 1),
             "ast": round(r["ast"] / g, 1), "stl": round(r["stl"] / g, 1), "blk": round(r["blk"] / g, 1), "tov": round(r["tov"] / g, 1), "pf": round(r["pf"] / g, 1),
             "tpm": round(r["tpm"] / g, 1), "tpa": round(r["tpa"] / g, 1), "fg": round(r["fgm"] / r["fga"], 3) if r["fga"] else None,
             "ft": round(r["ftm"] / r["fta"], 3) if r["fta"] else None, "pm": round(r["pm"] / g, 1), "last": r["last"]})
    P.sort(key=lambda x: -x["min"])
    put("rosters", t, {"team": t, "players": P, "injuries": INJ.get(t, []), "asof": asof, "src": "ESPN 박스스코어 집계(전 경기·출전 시간 포함) · 부상: ESPN"})
# standings
rec = {}
for b in sorted(boxes, key=lambda x: x["start"]):
    h, a = b["home"], b["away"]
    for t, me, op, home in ((h, b["score"][h], b["score"][a], 1), (a, b["score"][a], b["score"][h], 0)):
        r = rec.setdefault(t, {"w": 0, "l": 0, "hw": 0, "hl": 0, "aw": 0, "al": 0, "pf": 0, "pa": 0, "last": []}); win = me > op
        r["w" if win else "l"] += 1; r[("h" if home else "a") + ("w" if win else "l")] += 1; r["pf"] += me; r["pa"] += op; r["last"].append("W" if win else "L")
for t, r in rec.items():
    n = r["w"] + r["l"]; r["gp"] = n; r["diff"] = round((r["pf"] - r["pa"]) / n, 1); s = r["last"]; k = 0
    while k < len(s) and s[-1 - k] == s[-1]: k += 1
    r["streak"] = s[-1] + str(k); r["last"] = "".join(s[-5:])
put("meta", "standings", {"asof": now, "teams": rec, "src": "ESPN 경기 결과 집계"})
games = [{"id": b["id"], "start": b["start"], "home": b["home"], "away": b["away"], "hs": b["score"][b["home"]], "as": b["score"][b["away"]], "status": "closed", "lines": b.get("lines")} for b in boxes]
with open("upcoming.txt", "w") as f:
    for g in upcoming:
        games.append({"id": "e" + g["eid"], "eid": g["eid"], "start": g["start"], "home": g["home"], "away": g["away"], "status": "inprogress" if g["state"] == "in" else "scheduled", "odds": g.get("odds"), "lines": g.get("lines")})
        f.write(f"e{g['eid']} {g['start'].replace('Z','')[:16]} {g['home']} {g['away']}\n")
# line history: first-seen + every refresh for upcoming games (our own record of movement)
LH = json.load(open("line_hist.json")) if os.path.exists("line_hist.json") else {}
for g in upcoming:
    L = (g.get("lines") or {}).get("close")
    if not L: continue
    h_ = LH.setdefault(g["eid"], {"home": g["home"], "away": g["away"], "start": g["start"], "snaps": []})
    if not h_["snaps"] or {k: h_["snaps"][-1][k] for k in ("spread", "total")} != L: h_["snaps"].append({**L, "at": now})
json.dump(LH, open("line_hist.json", "w"))
for gm in games:
    if gm.get("eid") and gm["eid"] in LH: gm["moves"] = LH[gm["eid"]]["snaps"][-6:]
put("meta", "schedule", {"asof": now, "games": games, "src": "ESPN"})
V = json.load(open("versions.json")) if os.path.exists("versions.json") else {}
for w in W:
    v = V.get(f"{w['collection']}/{w['doc_id']}")
    if v: w["if_version"] = v
for i in range(0, len(W), 50): json.dump(W[i:i + 50], open(f"writes_espn_{i // 50}.json", "w"))
print(f"finals {len(finals)} upcoming {len(upcoming)} writes {len(W)} batches {(len(W) + 49) // 50} injuries {sum(map(len, INJ.values()))} teams {len(teams)}")
