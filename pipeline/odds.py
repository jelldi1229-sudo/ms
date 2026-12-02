"""API-Sports: today's NBA/KBL games + odds (basketball v1) and major soccer fixtures (football v3).
Free plan = 100 requests/day per API and 10/minute, so odds are refreshed at most every ODDS_HOURS (default 4)
and each refresh is saved as a snapshot (model/odds/<date>.json: latest + history for line-movement charts).
Needs env APISPORTS_KEY; without it this step is skipped and the site falls back to ESPN/DraftKings lines."""
import os, sys, time, json, urllib.request, datetime as dt
from common import ODDS_DIR, FULL, kbl_name, now_kst, load, save

KEY = os.environ.get("APISPORTS_KEY", "").strip()
HOURS = float(os.environ.get("ODDS_HOURS", "4"))
BB, FB = "https://v1.basketball.api-sports.io", "https://v3.football.api-sports.io"
_hits = []
def get(base, path):
    global _hits
    _hits = [t for t in _hits if time.time() - t < 60]
    if len(_hits) >= 9: time.sleep(61 - (time.time() - _hits[0])); _hits = []
    _hits.append(time.time())
    req = urllib.request.Request(base + path, headers={"x-apisports-key": KEY})
    d = json.load(urllib.request.urlopen(req, timeout=30))
    e = d.get("errors"); m = e if isinstance(e, list) else list((e or {}).values())
    if m: raise RuntimeError(" ".join(map(str, m)))
    return d

def main_pair(vals, A, B):
    m = {}
    for v in vals or []:
        s = str(v["value"]); i = s.find(" ")
        if i < 0: continue
        try: l = float(s[i + 1:])
        except ValueError: continue
        p = m.setdefault(l, {"l": l}); side = s[:i]
        if side == A: p["a"] = float(v["odd"])
        elif side == B: p["b"] = float(v["odd"])
    ps = [p for p in m.values() if "a" in p and "b" in p]
    if not ps: return None
    p = min(ps, key=lambda p: abs(p["a"] - p["b"])); return [p["l"], p["a"], p["b"]]

def parse_bb(resp):
    """bookmakers -> {ml:[h,a], ah:[line,h,a], ou:[line,o,u], bk, h1_ah, h1_ou, h1_3w, q3_ah}"""
    bks = (resp or [{}])[0].get("bookmakers", []) if resp else []
    if not bks: return None
    pick = next((b for b in bks if b["name"] == "Pinnacle"), None) or next((b for b in bks if b["name"] == "Bet365"), None) or bks[0]
    bet = lambda b, n: next((t for t in b["bets"] if t["name"] == n), None)
    out = {"bk": pick["name"]}
    ha = bet(pick, "Home/Away")
    if ha:
        d = {v["value"]: float(v["odd"]) for v in ha["values"]}
        if "Home" in d and "Away" in d: out["ml"] = [d["Home"], d["Away"]]
    ah = bet(pick, "Asian Handicap"); ou = bet(pick, "Over/Under")
    if ah: out["ah"] = main_pair(ah["values"], "Home", "Away")
    if ou: out["ou"] = main_pair(ou["values"], "Over", "Under")
    def first(name, A, B):
        for b in bks:
            t = bet(b, name)
            if t:
                p = main_pair(t["values"], A, B)
                if p: return p + [b["name"]]
        return None
    out["h1_ah"] = first("Asian Handicap First Half", "Home", "Away"); out["h1_ou"] = first("Over/Under 1st Half", "Over", "Under")
    out["q3_ah"] = first("Asian Handicap (3rd Quarter)", "Home", "Away")
    for b in bks:
        t = bet(b, "1st Half 3Way Result")
        if t:
            d = {v["value"]: float(v["odd"]) for v in t["values"]}
            if all(k in d for k in ("Home", "Draw", "Away")): out["h1_3w"] = [d["Home"], d["Draw"], d["Away"]]; break
    return out

MAJOR = [2, 3, 848, 39, 140, 135, 78, 61, 292, 293, 17, 18, 1, 4, 5, 10, 29, 30, 31, 32, 34, 37, 40, 45, 48, 143, 137, 81, 66, 88, 94, 98, 253, 307]
LGK = {39: "프리미어리그", 140: "라리가", 135: "세리에 A", 78: "분데스리가", 61: "리그 1", 2: "챔피언스리그", 3: "유로파리그", 848: "컨퍼런스리그",
       292: "K리그1", 293: "K리그2", 98: "J1리그", 17: "AFC 챔스 엘리트", 18: "AFC 챔스 투", 1: "월드컵", 4: "유로", 5: "네이션스리그", 10: "A매치 친선",
       29: "월드컵 예선(아프리카)", 30: "월드컵 예선(아시아)", 31: "월드컵 예선(북중미)", 32: "월드컵 예선(유럽)", 34: "월드컵 예선(남미)",
       37: "월드컵 예선 PO", 40: "챔피언십", 45: "FA컵", 48: "EFL컵", 143: "코파 델 레이", 137: "코파 이탈리아", 81: "DFB 포칼",
       66: "쿠프 드 프랑스", 88: "에레디비시", 94: "프리메이라리가", 253: "MLS", 307: "사우디 프로리그"}

def run(date, hours=None):
    hours = HOURS if hours is None else hours
    """date = KST YYYY-MM-DD. Returns the saved snapshot dict (or the previous one when not due / no key)."""
    fn = os.path.join(ODDS_DIR, f"{date}.json"); cur = load(fn, {}) or {}
    if not KEY:
        print("odds: APISPORTS_KEY 없음 — 건너뜀"); return cur
    last = cur.get("fetched_at")
    lt = dt.datetime.fromisoformat(last) if last else None
    if lt and lt.tzinfo is None: lt = lt.replace(tzinfo=now_kst().tzinfo)
    if lt and (now_kst() - lt).total_seconds() < hours * 3600:
        print(f"odds: {date} 최근 {last} 에 받음 — 재사용"); return cur
    snap = {"fetched_at": now_kst().isoformat(timespec="minutes"), "nba": {}, "kbl": [], "soccer": [], "errors": []}
    try:
        g = get(BB, f"/games?date={date}&timezone=Asia/Seoul")["response"]
        nba = [x for x in g if x["league"]["id"] == 12]; kbl = [x for x in g if x["league"]["id"] == 91]
        for x in nba + kbl:
            try: o = parse_bb(get(BB, f"/odds?game={x['id']}")["response"])
            except Exception as e: o = None; snap["errors"].append(f"odds {x['id']}: {e}")
            if x["league"]["id"] == 12:
                h, a = FULL.get(x["teams"]["home"]["name"]), FULL.get(x["teams"]["away"]["name"])
                if h and a: snap["nba"][(a + h).lower()] = {"odds": o, "status": x["status"]["short"]}
            else:
                snap["kbl"].append({"id": f"kbl{x['id']}", "time": x["date"][11:16], "h": kbl_name(x["teams"]["home"]["name"]), "a": kbl_name(x["teams"]["away"]["name"]),
                                    "status": x["status"]["short"], "sh": x["scores"]["home"]["total"], "sa": x["scores"]["away"]["total"], "odds": o})
    except Exception as e:
        snap["errors"].append(f"basketball: {e}")
    try:
        f = get(FB, f"/fixtures?date={date}&timezone=Asia/Seoul")["response"]
        for x in f:
            lid = x["league"]["id"]
            if lid not in MAJOR: continue
            snap["soccer"].append({"id": f"fb{x['fixture']['id']}", "lid": lid, "lg": LGK.get(lid, x["league"]["name"]), "country": x["league"]["country"],
                                   "round": x["league"].get("round"), "time": x["fixture"]["date"][11:16], "status": x["fixture"]["status"]["short"],
                                   "h": x["teams"]["home"]["name"], "a": x["teams"]["away"]["name"], "hl": x["teams"]["home"]["logo"], "al": x["teams"]["away"]["logo"],
                                   "gh": x["goals"]["home"], "ga": x["goals"]["away"]})
    except Exception as e:
        snap["errors"].append(f"football: {e}")
    if snap["errors"] and not (snap["nba"] or snap["kbl"] or snap["soccer"]):
        print(f"odds: {date} 못 받음 — 다음 실행 때 다시", snap["errors"][:1]); return cur
    hist = cur.get("history", [])
    hist.append({"t": snap["fetched_at"], "nba": {k: {kk: v["odds"].get(kk) for kk in ("ml", "ah", "ou")} for k, v in snap["nba"].items() if v.get("odds")}})
    snap["history"] = hist[-40:]
    save(fn, snap)
    print(f"odds: {date} NBA {len(snap['nba'])} · KBL {len(snap['kbl'])} · 축구 {len(snap['soccer'])} · 오류 {len(snap['errors'])}")
    return snap

if __name__ == "__main__":
    run(sys.argv[1])
