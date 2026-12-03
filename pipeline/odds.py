"""API-Sports: today's NBA games + odds (basketball v1).
Free plan = 100 requests/day per API and 10/minute, so odds are refreshed at most every ODDS_HOURS (default 4)
and each refresh is saved as a snapshot (model/odds/<date>.json: latest + history for line-movement charts).
Needs env APISPORTS_KEY; without it this step is skipped and the site falls back to ESPN/DraftKings lines."""
import os, sys, time, json, urllib.request, datetime as dt
from common import ODDS_DIR, FULL, KST, now_kst, load, save

KEY = os.environ.get("APISPORTS_KEY", "").strip()
HOURS = float(os.environ.get("ODDS_HOURS", "4"))
BB = "https://v1.basketball.api-sports.io"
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

def run(date, hours=None):
    hours = HOURS if hours is None else hours
    """date = KST YYYY-MM-DD. Returns the saved snapshot dict (or the previous one when not due / no key)."""
    fn = os.path.join(ODDS_DIR, f"{date}.json"); cur = load(fn, {}) or {}
    if not KEY:
        print("odds: APISPORTS_KEY 없음 — 건너뜀"); return cur
    last = cur.get("fetched_at")
    lt = dt.datetime.fromisoformat(last).replace(tzinfo=KST) if last else None   # 저장된 시각은 한국 시간 값 (예전 파일은 +00:00 표기가 붙어 있어도 값은 한국 시간)
    if lt and (now_kst() - lt).total_seconds() < hours * 3600:
        print(f"odds: {date} 최근 {last} 에 받음 — 재사용"); return cur
    snap = {"fetched_at": now_kst().isoformat(timespec="minutes"), "nba": {}, "errors": []}
    try:
        g = get(BB, f"/games?date={date}&timezone=Asia/Seoul")["response"]
        nba = [x for x in g if x["league"]["id"] == 12]
        for x in nba:
            try: o = parse_bb(get(BB, f"/odds?game={x['id']}")["response"])
            except Exception as e: o = None; snap["errors"].append(f"odds {x['id']}: {e}")
            h, a = FULL.get(x["teams"]["home"]["name"]), FULL.get(x["teams"]["away"]["name"])
            if h and a: snap["nba"][(a + h).lower()] = {"odds": o, "status": x["status"]["short"]}
    except Exception as e:
        snap["errors"].append(f"basketball: {e}")
    if snap["errors"] and not snap["nba"]:
        print(f"odds: {date} 못 받음 — 다음 실행 때 다시", snap["errors"][:1]); return cur
    hist = cur.get("history", [])
    hist.append({"t": snap["fetched_at"], "nba": {k: {kk: v["odds"].get(kk) for kk in ("ml", "ah", "ou")} for k, v in snap["nba"].items() if v.get("odds")}})
    snap["history"] = hist[-40:]
    save(fn, snap)
    print(f"odds: {date} NBA {len(snap['nba'])} · 오류 {len(snap['errors'])}")
    return snap

if __name__ == "__main__":
    run(sys.argv[1])
