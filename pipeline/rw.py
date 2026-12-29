"""로토와이어 예상·확정 선발과 결장·불투명 명단을 저장된 파일에서 읽는다. 웹 페이지를 열지 않으므로 허용을 누를 사람이 없어도 된다.
깃허브가 사이트를 갱신할 때마다 로토와이어를 받아 model/backfill/dbdocs/rw_lineups.json 에 넣어 둔다.
  python3 pipeline/rw.py D            저장된 선발 보기 (origin/main 의 최신 파일을 읽는다)
  python3 pipeline/rw.py D --fresh    15분 넘게 지났으면 로토와이어를 새로 받게 하고 기다린 뒤 보기 (약 1분)
끝 코드 1 이면 자료가 낡았거나(60분 넘음) 이 날짜 경기와 맞지 않는 것이다."""
import json, os, re, subprocess, sys, time, unicodedata
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); F = "model/backfill/dbdocs/rw_lineups.json"; KST = timezone(timedelta(hours=9))
sh = lambda *a: subprocess.run(a, cwd=ROOT, capture_output=True, text=True)
def nm(n):
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", n))
def get():
    sh("git", "fetch", "-q", "origin", "main"); r = sh("git", "show", "origin/main:" + F)
    d = json.loads(r.stdout) if r.returncode == 0 and r.stdout else json.load(open(os.path.join(ROOT, F), encoding="utf-8"))
    d["t"] = datetime.strptime(d["asof"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=KST); return d
age = lambda d: (datetime.now(KST) - d["t"]).total_seconds() / 60

def main():
    D = sys.argv[1]; d = get()
    if "--fresh" in sys.argv and age(d) > 15:
        t0 = d["t"]; r = sh("gh", "workflow", "run", "lineup.yml", "--ref", "main", "-R", "jelldi1229-sudo/ms")
        if r.returncode: print("새로 받기 실행 실패:", r.stderr.strip()[:200])
        else:
            for _ in range(24):
                time.sleep(10); d = get()
                if d["t"] > t0: break
            else: print("4분을 기다렸지만 새 자료가 안 왔다. 저장된 자료를 보여 준다.")
    KO = {nm(k): v for k, v in json.load(open(os.path.join(ROOT, "model/names_ko.json"), encoding="utf-8")).items()}; ko = lambda n: KO.get(nm(n), n)
    S = json.load(open(os.path.join(ROOT, f"site/data/{D}.json"), encoding="utf-8"))
    EY = (json.load(open(os.path.join(ROOT, "model/talk_manual.json"), encoding="utf-8")).get(D) or {}).get("eye") or {}
    TAG = {"Out": "결장", "OFS": "시즌 아웃", "Doubt": "출전 어려움", "Ques": "불투명", "GTD": "불투명", "Prob": "출전 유력"}; bad = 0
    print(f"로토와이어 {d['asof']} 기준 ({age(d):.0f}분 전), 화면 날짜 {d.get('page') or '모름'}")
    if age(d) > 60: bad = 1; print("!! 60분 넘게 지난 자료다. --fresh 로 새로 받는다.")
    now = datetime.now(timezone.utc)
    for g in S["nba"]:
        if datetime.fromisoformat(g["start"].replace("Z", "+00:00")) <= now: print(f"\n{g['id']} 시작함 — 보지 않는다"); continue
        us = datetime.fromisoformat(g["start"].replace("Z", "+00:00")) - timedelta(hours=5); T = {s: d["teams"].get(g[s]["k"]) for s in "ha"}
        print(f"\n{g['id']} {g['h']['n']}-{g['a']['n']} {g['time']}")
        if not all(T.values()) or any(T[s].get("opp") not in (None, g["a" if s == "h" else "h"]["k"]) for s in "ha"): bad = 1; print("  !! 로토와이어 화면에 아직 이 대진이 없다 — 다른 날 경기다"); continue
        if d.get("page") and d["page"] != f"{us:%B} {us.day}, {us.year}": bad = 1; print(f"  !! 화면 날짜({d['page']})가 이 경기의 미국 날짜({us:%B} {us.day}, {us.year})와 다르다")
        L = (EY.get(g["id"]) or {}).get("lineup") or {}
        for s in "ah":
            t = T[s]; five = [ko(p[1]) for p in t["starters"]]; old = [x.split("(")[0] for x in L.get(s) or []]
            print(f"  {g[s]['n']} {t['status']}: " + ", ".join(f"{i + 1}번 {n}" + (f"({TAG.get(p[2], p[2])})" if p[2] else "") for i, (n, p) in enumerate(zip(five, t["starters"]))))
            print(f"    {s}: {json.dumps(five, ensure_ascii=False)}")
            M = [f"{ko(n)} {TAG.get(x, x)}" for n, x in t["mnp"]]; print("    명단: " + (", ".join(M) or "없음"))
            if old and set(old) != set(five): print(f"    ** 적어 둔 선발과 다름: 빠짐 {sorted(set(old) - set(five))}, 새로 {sorted(set(five) - set(old))}")
    sys.exit(bad)
if __name__ == "__main__": main()
