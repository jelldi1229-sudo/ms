"""API-Sports 배구: 한국 V리그 남녀부 데이터 범위 점검 (호출 약 8회, 키는 출력하지 않음). 결과는 로그에만 찍는다."""
import os, json, urllib.request, urllib.parse, datetime as dt
KEY = os.environ.get("APISPORTS_KEY", "").strip()
B = "https://v1.volleyball.api-sports.io"
def get(path, **q):
    url = B + path + ("?" + urllib.parse.urlencode(q) if q else "")
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"x-apisports-key": KEY}), timeout=30)
    d = json.load(r); print("  [%s] 남은 호출: %s/%s" % (path, r.headers.get("x-ratelimit-requests-remaining"), r.headers.get("x-ratelimit-requests-limit")))
    if d.get("errors"): print("  errors:", d["errors"])
    return d.get("response", [])
if not KEY: raise SystemExit("APISPORTS_KEY 없음")
L = get("/leagues", country="South-Korea")
for x in L:
    print("리그", x["id"], x["name"], x.get("type"), [(s["season"], s.get("current")) for s in x.get("seasons", [])][-4:])
cur = [(x["id"], x["name"], max(s["season"] for s in x["seasons"])) for x in L if x.get("seasons") and "V" in x["name"].upper()]
print("후보:", cur)
for lid, nm, season in cur[:3]:
    G = get("/games", league=lid, season=season)
    print(nm, season, "경기 수", len(G))
    for g in G[:2] + G[-3:]:
        print("  ", g.get("date"), g["status"]["short"], g["teams"]["home"]["name"], "vs", g["teams"]["away"]["name"], "| 세트:", g.get("periods"), "| 점수:", g.get("scores"))
    if G:
        gid = G[-1]["id"]
        O = get("/odds", game=gid)
        print("  배당 응답", len(O), "건", [ (b.get("name"), [v.get("name") for v in b.get("bets", [])][:8]) for o in O[:1] for b in o.get("bookmakers", [])[:2]] if O else "")
        T = get("/games/statistics/teams", id=gid) if False else []
