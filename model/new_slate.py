"""Build slate.json for the next KST day from backfill/dbdocs/meta_schedule.json (+ ESPN injuries, box docs).
python3 new_slate.py 2026-10-30            (KST date; run after backfill/espn.py + players.py)
(copied from the NBA 베팅 보드 model/new_slate.py.txt)"""
import json, sys, os, glob, datetime as dt, shutil
M = os.path.dirname(os.path.abspath(__file__)); os.chdir(M)
KD = sys.argv[1]
S = json.load(open("backfill/dbdocs/meta_schedule.json"))["games"]
NK = json.load(open("names_ko.json")) if os.path.exists("names_ko.json") else {}
PL = json.load(open("backfill/players.json"))
kst = lambda s: dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ") + dt.timedelta(hours=9)
usd = lambda s: (dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date()
DOC = {}
for f in glob.glob("backfill/docs/*.json"):
    d = json.load(open(f)); DOC[d["id"]] = d
CL = sorted([g for g in S if g.get("status") == "closed"], key=lambda g: g["start"])
NEW_TEAMS = set()
WD = "월화수목금토일"
def factors(t, g):
    d = usd(g["start"]); prev = [x for x in CL if t in (x["home"], x["away"]) and usd(x["start"]) < d]
    if not prev: return dict(b2b=False, three_in_four=False, tz=0, heavy_min=0, rest=3), None
    p = prev[-1]; rest = (d - usd(p["start"])).days - 1
    n4 = sum(1 for x in prev if (d - usd(x["start"])).days <= 3) + 1
    heavy = 0; box = DOC.get(p["id"]) or DOC.get(p.get("id", "").lstrip("e"))
    if box:
        heavy = sum(1 for pl in (box.get("ps") or {}).get(t, []) if (pl.get("min") or 0) >= 38)
    return dict(b2b=rest == 0, three_in_four=n4 >= 3, tz=0, heavy_min=heavy, rest=rest), p
games = []
for g in sorted([x for x in S if kst(x["start"]).date().isoformat() == KD and x.get("status") == "scheduled"], key=lambda x: x["start"]):
    h, a = g["home"], g["away"]; fh, ph = factors(h, g); fa, pa = factors(a, g)
    L = g.get("lines") or {}; cl = L.get("close") or {}; op = L.get("open") or cl; ml = L.get("ml") or {}
    def lastgame(t, p):
        if not p: return f"{t}: 직전 경기 없음"
        return f"{t}: 직전 {p['away']}@{p['home']} {usd(p['start']).strftime('%m/%d')}(미국)"
    unc = []
    for t in (a, h):
        try: inj = json.load(open(f"backfill/dbdocs/rosters_{t}.json")).get("injuries", [])
        except Exception: inj = []
        pl = {p["name"]: p for p in PL.get(t, {}).get("players", [])}
        for i in inj:
            if i["status"] in ("Out",): continue
            p = {"Doubtful": 0.75, "Questionable": 0.5, "Day-To-Day": 0.5}.get(i["status"], 0.5)
            if i["player"] in pl: unc.append((pl[i["player"]]["min"], dict(team=t, p=p, d_off=None, d_de=None, ko=NK.get(i["player"], i["player"]), full=i["player"])))
    unc.sort(key=lambda x: -x[0]); unc = [u[1] for u in unc]
    games.append(dict(away=a, home=h, id=g["id"], eid=g["eid"], kst=kst(g["start"]).strftime("%H:%M"),
                      time=f"{kst(g['start']).month}/{kst(g['start']).day}({WD[kst(g['start']).weekday()]}) {kst(g['start']).strftime('%H:%M')} KST",
                      factors=dict(home=fh, away=fa), sit=0, note=f"{lastgame(a, pa)} · {lastgame(h, ph)}",
                      unc=unc[0] if unc else None, unc2=unc[1:], mkt=[cl.get("spread"), cl.get("total")], open=[op.get("spread"), op.get("total")],
                      ml=dict(home=ml.get("home"), away=ml.get("away")), grade="B",
                      ctx=[], players=[], picks=[], against=[]))
old = json.load(open("slate.json"))
shutil.copy("slate.json", f"slate_{old['date']}.json")
d0 = dt.date.fromisoformat(KD)
slate = dict(date=KD, date_label=f"{d0.month}월 {d0.day}일({WD[d0.weekday()]})", us_date=str(d0 - dt.timedelta(days=1)),
             lede="", warn="시장 라인은 ESPN(DraftKings), 부상은 ESPN 기준", limits="", sources=old.get("sources", []), games=games)
json.dump(slate, open("slate.json", "w"), ensure_ascii=False, indent=1)
for g in games: print(g["away"], g["home"], g["kst"], g["mkt"], g["open"], "unc:", g["unc"] and g["unc"]["full"], [u["full"] for u in g["unc2"]], "rest", g["factors"]["away"]["rest"], g["factors"]["home"]["rest"])
