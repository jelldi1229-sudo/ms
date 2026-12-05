"""Full refresh: ESPN → ratings → odds → build today/tomorrow (KST) → site/data/index.json.
Run from the repo root: python3 pipeline/run.py"""
import os, sys, subprocess, glob, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import MODEL, BACK, DATA, kst_date, now_kst, save
import odds

def sh(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    print(r.stdout[-1500:]); print(r.stderr[-1500:], file=sys.stderr)
    if r.returncode: raise SystemExit(f"실패: {' '.join(cmd)}")

PY = sys.executable; HERE = os.path.dirname(os.path.abspath(__file__))
sh([PY, "espn.py", "--from", os.environ.get("SEASON_FROM", "2026-10-20"), "--days-ahead", "2"], BACK)
sh([PY, "players.py"], BACK)
subprocess.run([PY, os.path.join(HERE, "prevseason.py")], cwd=HERE)   # 지난 시즌 결과(한 번만 받고 이후엔 건너뜀) — 실패해도 계속
sh([PY, os.path.join(HERE, "daily_update.py")], HERE)
sh([PY, "teamstats.py"], MODEL)
dates = [kst_date(0), kst_date(1)]
for i, d in enumerate(dates):
    try: odds.run(d, hours=None if i == 0 else 12)
    except Exception as e: print('odds 실패(분석은 계속):', e)   # 무료 플랜 100회/일: 오늘 4~6시간, 내일 12시간 간격
    sh([PY, os.path.join(HERE, "build.py"), d], HERE)
sh([PY, os.path.join(HERE, "calibrate.py")], HERE)
sh([PY, os.path.join(HERE, "linelog.py")], HERE)
sh([PY, os.path.join(HERE, "grade.py")], HERE)
import shutil
for _f in ("qblend.json", "liveblend.json", "names_ko.json"):
    _q = os.path.join(os.path.dirname(HERE), "model", _f)
    if os.path.exists(_q): shutil.copy(_q, os.path.join(os.path.dirname(HERE), "site", "data", _f))
files = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(DATA, "20*.json")))
keep = files   # 시즌 내내 보관 (하루 20~65KB)
save(os.path.join(DATA, "index.json"), {"dates": keep, "today": dates[0], "updated": now_kst().strftime("%Y-%m-%d %H:%M")})
print("완료", dates)
