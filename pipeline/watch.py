"""경기 시간대 감시: 2분마다 ESPN 부상 명단·경기 상태를 보고, 오늘 경기 팀의 결장 명단이 바뀌면
update.yml(데이터 갱신 + 모델 재계산 + 배포)을 바로 실행한다. 바뀐 게 없어도 20분마다 한 번 실행."""
import json, os, time, hashlib, urllib.request, datetime as dt

REPO, TOKEN = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]
END = time.time() + float(os.environ.get("WATCH_MINUTES", "330")) * 60
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/"
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "ms-watch"}), timeout=20) as r: return json.load(r)
def dispatch(why):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/actions/workflows/update.yml/dispatches", method="POST",
                                 data=b'{"ref":"main"}', headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20); print(time.strftime("%H:%M:%S"), "갱신 실행:", why, flush=True); return True
    except Exception as e:
        print("실행 요청 실패", e, flush=True); return False
def slate():
    kst = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9); games = []
    for d in {(kst - dt.timedelta(hours=14)).strftime("%Y%m%d"), (kst - dt.timedelta(hours=38)).strftime("%Y%m%d")}:
        for e in get(ESPN + f"scoreboard?dates={d}").get("events", []):
            c = e["competitions"][0]; games.append((e["status"]["type"]["state"], [x["team"]["displayName"].split()[-1] for x in c["competitors"]]))
    return games
last_sig, last_run = None, 0
while time.time() < END:
    try:
        games = slate(); pre = {t for st, ts in games if st == "pre" for t in ts}; active = any(st != "post" for st, _ in games)
        inj = get(ESPN + "injuries")
        rows = sorted((t["displayName"].split()[-1], i["athlete"]["displayName"], i.get("status", ""))
                      for t in inj.get("injuries", []) for i in t.get("injuries", []) if t["displayName"].split()[-1] in pre)
        sig = hashlib.md5(json.dumps(rows).encode()).hexdigest()
        if last_sig is not None and sig != last_sig and time.time() - last_run > 150:
            old = set(json.loads(prev_rows)); new = set(map(tuple, rows))
            ch = [f"{n}({s})" for _, n, s in sorted(new - old)][:6]
            if dispatch("부상 명단 변경 " + ", ".join(ch)): last_run = time.time()
        elif active and time.time() - last_run > 20 * 60:
            if dispatch("정기 갱신"): last_run = time.time()
        last_sig, prev_rows = sig, json.dumps(rows)
        if not active and not pre: print("오늘 경기 모두 종료 — 감시 끝"); break
    except Exception as e:
        print("확인 실패(다음에 다시):", e, flush=True)
    time.sleep(min(120, max(0, END - time.time())))
