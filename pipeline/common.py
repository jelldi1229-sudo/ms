"""Shared paths and helpers for the matchboard pipeline."""
import json, os, datetime as dt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = os.path.join(ROOT, "model")
BACK = os.path.join(MODEL, "backfill")
SITE = os.path.join(ROOT, "site")
DATA = os.path.join(SITE, "data")
STATE = os.path.join(MODEL, "state.json")
ODDS_DIR = os.path.join(MODEL, "odds")

KO = {"ATL": "애틀랜타", "BOS": "보스턴", "BKN": "브루클린", "CHA": "샬럿", "CHI": "시카고", "CLE": "클리블랜드", "DAL": "댈러스", "DEN": "덴버",
      "DET": "디트로이트", "GSW": "골든스테이트", "HOU": "휴스턴", "IND": "인디애나", "LAC": "LA 클리퍼스", "LAL": "LA 레이커스", "MEM": "멤피스",
      "MIA": "마이애미", "MIL": "밀워키", "MIN": "미네소타", "NOP": "뉴올리언스", "NYK": "뉴욕", "OKC": "오클라호마시티", "ORL": "올랜도",
      "PHI": "필라델피아", "PHX": "피닉스", "POR": "포틀랜드", "SAC": "새크라멘토", "SAS": "샌안토니오", "TOR": "토론토", "UTA": "유타", "WAS": "워싱턴"}
# API-Sports (basketball v1) team name -> ESPN abbreviation
FULL = {"Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN", "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI",
        "Cleveland Cavaliers": "CLE", "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET", "Golden State Warriors": "GSW",
        "Houston Rockets": "HOU", "Indiana Pacers": "IND", "Los Angeles Clippers": "LAC", "LA Clippers": "LAC", "Los Angeles Lakers": "LAL",
        "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL", "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP",
        "New York Knicks": "NYK", "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI", "Phoenix Suns": "PHX",
        "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS", "Toronto Raptors": "TOR", "Utah Jazz": "UTA",
        "Washington Wizards": "WAS"}
KBL_KO = [("knights", "서울 SK"), ("sono", "고양 소노"), ("jungkwan", "안양 정관장"), ("kgc", "안양 정관장"), ("sakers", "창원 LG"), ("kcc", "부산 KCC"),
          ("sonic", "수원 KT"), ("mobis", "울산 현대모비스"), ("promy", "원주 DB"), ("wonju", "원주 DB"), ("samsung", "서울 삼성"), ("thunders", "서울 삼성"),
          ("kogas", "대구 한국가스공사"), ("pegasus", "대구 한국가스공사")]
def kbl_name(n):
    low = n.lower()
    for k, v in KBL_KO:
        if k in low: return v
    return n

def now_kst():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)
def kst_date(offset=0):
    return (now_kst() + dt.timedelta(days=offset)).date().isoformat()

def load(path, default=None):
    try: return json.load(open(path))
    except Exception: return default
def save(path, obj, compact=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":") if compact else None, indent=None if compact else 1)
