"""[12/18] 현재 로스터(ESPN 팀 로스터) + 예상 라인업(RotoWire) 동기화.
트레이드로 나간 선수는 그 팀 박스스코어 기록에 남아 있어서 계속 '그 팀 선수'로 잡히던 문제를 고친다.
 - dbdocs/rosters_{T}.json 에 now(현재 로스터 이름), gone(최근 그 팀에서 뛰었는데 지금 로스터에 없는 선수), new(지금 로스터에 있는데 그 팀 기록이 없는 선수)
   를 쓰고, gone 선수는 injuries 에 status "Out", traded True 로 넣는다 → players.py·lineup.py·모델이 자동으로 '빠진 선수'로 처리.
 - dbdocs/rw_lineups.json: RotoWire 예상/확정 라인업 {팀: {status, starters:[[pos, name]], mnp:[[name, tag]]}}
실패해도 파이프라인은 계속 (기존 파일 유지). Usage: python3 roster_now.py (model/backfill 에서, espn.py 다음 players.py 전에)"""
import json, os, re, sys, unicodedata, urllib.request, datetime as dt

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
ALIAS = {"GS": "GSW", "NY": "NYK", "NO": "NOP", "NOR": "NOP", "SA": "SAS", "PHO": "PHX", "WSH": "WAS", "UTAH": "UTA", "BRK": "BKN", "CHO": "CHA", "CHH": "CHA"}
ab = lambda s: ALIAS.get((s or "").upper().strip(), (s or "").upper().strip())

def get(url, t=25):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=t) as r: return r.read().decode("utf-8", "replace")

def norm(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", n); return re.sub(r"[^a-z]", "", n)

def espn_rosters():
    teams = json.loads(get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams"))
    out = {}
    for t in teams["sports"][0]["leagues"][0]["teams"]:
        t = t["team"]; k = ab(t["abbreviation"])
        try:
            d = json.loads(get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{t['id']}/roster"))
            out[k] = [dict(name=a.get("displayName"), pos=(a.get("position") or {}).get("abbreviation", ""),
                           inj=[i.get("status") for i in a.get("injuries", [])]) for a in d.get("athletes", [])]
        except Exception as e: print("로스터 실패", k, repr(e))
    return out

META = {}
def rotowire():
    """RotoWire NBA 라인업 페이지 파싱 — 팀별 {status, starters, mnp}. 구조가 바뀌면 빈 dict."""
    try: h = get("https://www.rotowire.com/basketball/nba-lineups.php")
    except Exception as e: print("RotoWire 실패", repr(e)); return {}
    res = {}; m = re.search(r"(?:January|February|March|April|May|June|October|November|December)\s+\d{1,2},\s+20\d\d", re.sub(r"<[^>]+>", " ", h[h.find("<body"):]))
    META["page"] = m.group(0) if m else ""   # 화면에 적힌 미국 날짜 (다른 날 화면인지 가리는 용도)
    blocks = re.split(r'<div class="lineup is-nba', h)[1:]
    for b in blocks:
        abbrs = re.findall(r'class="lineup__abbr">\s*([A-Z]{2,4})\s*<', b)
        lists = re.split(r'<ul class="lineup__list is-(visit|home)', b)
        if len(abbrs) < 2 or len(lists) < 5: continue
        side = {"visit": ab(abbrs[0]), "home": ab(abbrs[1])}
        for i in range(1, len(lists) - 1, 2):
            tm = side.get(lists[i]); body = lists[i + 1].split("</ul>")[0]
            if not tm: continue
            stm = re.search(r'class="lineup__status[^"]*"[^>]*>\s*([^<]+?)\s*<', body)
            status = "확정" if stm and "confirm" in stm.group(1).lower() else "예상"
            parts = re.split(r'class="lineup__title[^"]*"', body)
            def players(seg, with_tag):
                r = []
                for m in re.finditer(r'<li class="lineup__player[^"]*"[^>]*>(.*?)</li>', seg, re.S):
                    li = m.group(1)
                    pos = re.search(r'class="lineup__pos">\s*([A-Z]{1,2})\s*<', li); nm = re.search(r'<a[^>]*title="([^"]+)"', li)
                    tag = re.search(r'class="lineup__inj">\s*([^<]+?)\s*<', li)
                    if not nm: continue
                    r.append([pos.group(1) if pos else "", nm.group(1), tag.group(1) if tag else ""] if with_tag else [pos.group(1) if pos else "", nm.group(1), tag.group(1) if tag else ""])
                return r
            st = players(parts[0], False)[:5]; mnp = players(parts[1], True) if len(parts) > 1 else []
            if st: res[tm] = dict(opp=side["home" if lists[i] == "visit" else "visit"], home=lists[i] == "home", status=status, starters=[[p, n, t] for p, n, t in st], mnp=[[n, t or "?"] for _, n, t in mnp])
    print("RotoWire 라인업", len(res), "팀")
    return res

def save_rw(asof):
    rw = rotowire()
    if rw: json.dump(dict(asof=asof, page=META.get("page", ""), teams=rw), open("dbdocs/rw_lineups.json", "w"), ensure_ascii=False)
    return bool(rw)

def main():
    asof = (dt.datetime.utcnow() + dt.timedelta(hours=9)).strftime("%Y-%m-%d %H:%M KST")
    if "--rw" in sys.argv: sys.exit(0 if save_rw(asof) else 1)   # 선발만 빨리 새로 받기 (lineup.yml)
    try: R = espn_rosters()
    except Exception as e: print("ESPN 로스터 전체 실패", repr(e)); R = {}
    for t, now in R.items():
        if len(now) < 8: continue   # 응답 이상 — 건드리지 않음
        fn = f"dbdocs/rosters_{t}.json"
        if not os.path.exists(fn): continue
        d = json.load(open(fn))
        nows = {norm(p["name"]) for p in now}
        last = max([p.get("last", "") for p in d.get("players", [])] or [""])
        # 최근 30일 안에 그 팀에서 뛴 선수 중 지금 로스터에 없는 선수 = 팀을 떠남
        cut = (dt.date.fromisoformat(last) - dt.timedelta(days=30)).isoformat() if last else ""
        gone = [p["name"] for p in d.get("players", []) if norm(p["name"]) not in nows and p.get("last", "") >= cut and p.get("min", 0) >= 8]
        have = {norm(p["name"]) for p in d.get("players", [])}
        new = [p["name"] for p in now if norm(p["name"]) not in have]
        inj = [i for i in d.get("injuries", []) if not i.get("traded")]
        names_inj = {norm(i["player"]) for i in inj}
        for g in gone:
            if norm(g) not in names_inj: inj.append(dict(player=g, status="Out", note="트레이드 등으로 팀을 떠남(현재 ESPN 로스터에 없음)", ret="", traded=True))
        d.update(injuries=inj, now=[p["name"] for p in now], gone=gone, new=new, roster_asof=asof)
        json.dump(d, open(fn, "w"), ensure_ascii=False)
        if gone or new: print(t, "떠남", gone, "합류", new)
    save_rw(asof)

if __name__ == "__main__": main()
