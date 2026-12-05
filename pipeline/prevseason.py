"""지난 시즌(2025-26) 전 경기 결과를 한 번 받아 model/backfill/prev_season.json 에 저장 (이미 있으면 건너뜀).
행: [날짜(ET 기준 ESPN date 의 앞 10자), 홈, 원정, 홈점수, 원정점수, 구분(정규 2 / 플레이오프 3)]  — 팀 약어는 espn.py 와 같은 표기(UTA·NYK·GSW·SAS·NOP·WAS)."""
import os, sys, json, time, datetime as dt, urllib.request
from common import BACK

AB = {"UTAH": "UTA", "NY": "NYK", "GS": "GSW", "SA": "SAS", "NO": "NOP", "WSH": "WAS"}
OUT = os.path.join(BACK, "prev_season.json")
SEASON = 2026   # ESPN 은 시즌을 끝나는 해로 부름 (2025-26 = 2026)

def get(u):
    for i in range(4):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
        except Exception:
            if i == 3: raise
            time.sleep(2 + 3 * i)

def main():
    if os.path.exists(OUT) and "--force" not in sys.argv: print("prev_season.json 있음 — 건너뜀"); return
    base = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
    teams = [x["team"]["id"] for x in get(base + "/teams")["sports"][0]["leagues"][0]["teams"]]
    seen = {}
    for tid in teams:
        for st in (2, 3):
            try: ev = get(f"{base}/teams/{tid}/schedule?season={SEASON}&seasontype={st}").get("events", [])
            except Exception: continue
            for e in ev:
                c = e["competitions"][0]
                if c["status"]["type"]["state"] != "post": continue
                h = next(x for x in c["competitors"] if x["homeAway"] == "home"); a = next(x for x in c["competitors"] if x["homeAway"] == "away")
                sc = lambda x: int(float((x.get("score") or {}).get("value", 0)))
                seen[e["id"]] = [(dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")) - dt.timedelta(hours=5)).date().isoformat(), AB.get(h["team"]["abbreviation"], h["team"]["abbreviation"]), AB.get(a["team"]["abbreviation"], a["team"]["abbreviation"]), sc(h), sc(a), st]
    rows = sorted(seen.values())
    if len(rows) < 800: print("경기 수가 너무 적어 저장하지 않음:", len(rows)); sys.exit(1)
    json.dump({"season": "2025-26", "rows": rows}, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
    print("prev_season.json", len(rows), "경기")

if __name__ == "__main__": main()
