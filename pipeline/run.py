"""Full refresh: ESPN → ratings → odds → build today/tomorrow (KST) → site/data/index.json.
Run from the repo root: python3 pipeline/run.py"""
import os, sys, json, subprocess, glob, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, BACK, DATA, kst_date, now_kst, save
import odds

def sh(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    print(r.stdout[-1500:]); print(r.stderr[-1500:], file=sys.stderr)
    if r.returncode: raise SystemExit(f"실패: {' '.join(cmd)}")

PY = sys.executable; HERE = os.path.dirname(os.path.abspath(__file__))
sh([PY, "espn.py", "--from", os.environ.get("SEASON_FROM", "2026-10-20"), "--days-ahead", "2"], BACK)
subprocess.run([PY, "roster_now.py"], cwd=BACK)   # 현재 로스터(트레이드 반영)·RotoWire 예상 라인업 — 실패해도 계속
sh([PY, "players.py"], BACK)
subprocess.run([PY, os.path.join(HERE, "prevseason.py")], cwd=HERE)   # 지난 시즌 결과(한 번만 받고 이후엔 건너뜀) — 실패해도 계속
sh([PY, os.path.join(HERE, "daily_update.py")], HERE)
sh([PY, "teamstats.py"], MODEL)
try: subprocess.run([PY, os.path.join(HERE, "nbatrack.py")], cwd=HERE, timeout=150)   # NBA.com 추적 지표 — 막히면 건너뜀
except Exception as e: print("nbatrack 건너뜀", repr(e))
subprocess.run([PY, os.path.join(HERE, "guards.py")], cwd=HERE)
subprocess.run([PY, os.path.join(HERE, "pbp.py")], cwd=HERE)   # ESPN 경기 기록 집계(새 경기만) — 실패해도 계속
subprocess.run([PY, os.path.join(HERE, "teamstyle.py")], cwd=HERE)   # 팀 성향 (model/teamstyle.json)   # 팀별 1번·2번 유형 (model/guards.json) — 실패해도 계속
dates = [kst_date(0), kst_date(1)]
for i, d in enumerate(dates):
    try: odds.run(d, hours=None if i == 0 else 12)
    except Exception as e: print('odds 실패(분석은 계속):', e)   # 무료 플랜 100회/일: 오늘 4~6시간, 내일 12시간 간격
    sh([PY, os.path.join(HERE, "build.py"), d], HERE)
    subprocess.run([PY, os.path.join(HERE, "deepcheck.py"), d], cwd=HERE)   # 세부 점검(나오면/안 나오면·벤치·파울·흐름·조합·백투백) — 실패해도 계속
# 지난 며칠 날짜 파일: 늦게 끝나 '진행 중'으로 남은 경기를 결과로 채움 (안 그러면 픽 채점에서 빠짐)
try:
    _docs = {}
    for _f in glob.glob(os.path.join(os.path.dirname(HERE), "model", "backfill", "docs", "*.json")):
        try: _x = json.load(open(_f, encoding="utf-8"))
        except Exception: continue
        if _x.get("status") == "closed" and _x.get("eid"): _docs[str(_x["eid"])] = _x
    for _k in range(1, 6):
        _fn = os.path.join(DATA, kst_date(-_k) + ".json")
        if not os.path.exists(_fn): continue
        _D = json.load(open(_fn, encoding="utf-8")); _ch = 0
        for _g in _D.get("nba", []):
            _x = _docs.get(str(_g.get("eid") or ""))
            if _x and _g.get("status") != "final":
                _g["status"] = "final"; _g["score"] = {"a": _x["score"][_x["away"]], "h": _x["score"][_x["home"]]}; _ch += 1
        if _ch:
            save(_fn, _D, compact=True); print("지난 날짜 결과 채움", kst_date(-_k), _ch)
except Exception as e: print("지난 날짜 결과 채우기 실패:", e)
sh([PY, os.path.join(HERE, "calibrate.py")], HERE)
sh([PY, os.path.join(HERE, "linelog.py")], HERE)
sh([PY, os.path.join(HERE, "grade.py")], HERE)
subprocess.run([PY, os.path.join(HERE, "reasons.py")], cwd=HERE)   # 근거별 채점 (model/reason_log.json) — 실패해도 계속
import shutil
for _f in ("qblend.json", "liveblend.json", "names_ko.json"):
    _q = os.path.join(os.path.dirname(HERE), "model", _f)
    if os.path.exists(_q): shutil.copy(_q, os.path.join(os.path.dirname(HERE), "site", "data", _f))
files = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(DATA, "20*.json")))
keep = files   # 시즌 내내 보관 (하루 20~65KB)
save(os.path.join(DATA, "index.json"), {"dates": keep, "today": dates[0], "updated": now_kst().strftime("%Y-%m-%d %H:%M")})
print("완료", dates)
