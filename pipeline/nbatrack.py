"""NBA.com 추적 지표(패스·볼 소유) 받기 → model/nbatrack.json
- Passing: 잠재 어시스트, 어시스트 창출 득점, 하키 어시스트(직전 패스), 패스 수
- Possessions: 터치 수, 볼 소유 시간, 터치당 평균 시간·드리블
GitHub Actions 에서 돈다. NBA.com 이 막으면 그냥 건너뛰고 기존 파일을 둔다."""
import json, os, sys, time
import urllib.request, urllib.parse
from common import MODEL, save, now_kst

SEASON = os.environ.get("NBA_SEASON", "2026-27")
H = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
     "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com", "Accept": "application/json, text/plain, */*",
     "Accept-Language": "en-US,en;q=0.9", "x-nba-stats-origin": "stats", "x-nba-stats-token": "true"}
BASE = "https://stats.nba.com/stats/leaguedashptstats"
P = dict(College="", Conference="", Country="", DateFrom="", DateTo="", Division="", DraftPick="", DraftYear="", GameScope="", Height="",
         LastNGames=0, LeagueID="00", Location="", Month=0, OpponentTeamID=0, Outcome="", PORound=0, PerMode="PerGame", PlayerExperience="",
         PlayerOrTeam="Player", PlayerPosition="", Season=SEASON, SeasonSegment="", SeasonType="Regular Season", StarterBench="", TeamID=0,
         VsConference="", VsDivision="", Weight="")
def get(kind):
    for i in range(2):
        try:
            url = BASE + "?" + urllib.parse.urlencode(dict(P, PtMeasureType=kind))
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r: rs = json.loads(r.read())["resultSets"][0]
            return [dict(zip(rs["headers"], row)) for row in rs["rowSet"]]
        except Exception as e:
            print("nbatrack", kind, "실패", i + 1, repr(e)[:200]); time.sleep(3)
    return None
out = {}
for kind, keys in (("Passing", ("PASSES_MADE", "AST", "SECONDARY_AST", "POTENTIAL_AST", "AST_POINTS_CREATED", "AST_TO_PASS_PCT")),
                   ("Possessions", ("TOUCHES", "FRONT_CT_TOUCHES", "TIME_OF_POSS", "AVG_SEC_PER_TOUCH", "AVG_DRIB_PER_TOUCH", "PTS_PER_TOUCH"))):
    rows = get(kind)
    if rows is None: continue
    for r in rows:
        q = out.setdefault(r["PLAYER_NAME"], dict(team=r.get("TEAM_ABBREVIATION"), gp=r.get("GP"), min=r.get("MIN")))
        for k in keys:
            if k in r: q[k.lower()] = r[k]
if out:
    save(os.path.join(MODEL, "nbatrack.json"), dict(asof=now_kst().strftime("%Y-%m-%d %H:%M"), season=SEASON, players=out))
    print("nbatrack:", len(out), "명")
else:
    print("nbatrack: NBA.com 에서 못 받음 — 건너뜀"); sys.exit(0)
