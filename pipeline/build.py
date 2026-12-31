"""Build site/data/<KST date>.json: NBA analysis (ESPN power data + model sim) and odds.
python3 build.py 2026-12-03 [odds snapshot already saved by odds.py]"""
import json, glob, os, re, subprocess, sys, datetime as dt
import numpy as np
from common import MODEL, BACK, DATA, ODDS_DIR, KO, FULL, load, save, now_kst
import qblend
import pickml
import lineupform
import pickall
NICK = {}
for _full, _ab in FULL.items(): NICK.setdefault(_ab, _full.split()[-1])

D = sys.argv[1]
WD = "월화수목금토일"
def sh(cmd, cwd): return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout

# ---------- 1) slate → 결장 반영 → 시뮬 ----------
sh([sys.executable, "new_slate.py", D], MODEL)
SL = json.load(open(os.path.join(MODEL, "slate.json")))
ran = False
if SL["games"]:
    sh([sys.executable, "lineup.py", "--apply", "../slate.json"], BACK)
    sh([sys.executable, "sim.py", "."], MODEL); ran = True
    SL = json.load(open(os.path.join(MODEL, "slate.json")))
Z = np.load(os.path.join(MODEL, "samples.npz")) if ran else None
CAL = load(os.path.join(MODEL, "calib.json"), None) or {}
kM, dM, dT = CAL.get("kM", 1.0), CAL.get("dM", 0.0), CAL.get("dT", 0.0)
CAL_ON = abs(kM - 1) > 1e-6 or abs(dM) > 1e-6 or abs(dT) > 1e-6
TS = load(os.path.join(MODEL, "tshrink.json"), {}) or {}
KT = float(TS.get("k", 1.0)) if TS.get("adopted") else 1.0   # 총점 당김 계수(검증 후 채택): 총점 = 라인 + KT × (모델 − 라인)
DTG = 0.0   # 경기별 총점 이동량 (총점 분포 전체를 라인 쪽으로 옮김)
QSH = {}   # 쿼터 합성(qblend)으로 옮긴 양: 샘플 키 → 점수. 쿼터 모양만 바뀌고 경기 전체 값은 그대로
def zm(key, q=None):   # 자동 보정(채택된 경우만): 마진 = kM·m + dM, 총점 = t + dT (쿼터는 1/4씩)
    x = Z[key]; f = 1.0 if q in (None, "full") else (0.5 if q in ("h1", "h2") else 0.25)
    if key.endswith("_m"): return kM * x + dM * f + QSH.get(key, 0)
    if key.endswith("_t"): return x + (dT + DTG) * f + QSH.get(key, 0)
    return x
P = json.load(open(os.path.join(MODEL, "params.json")))
SH, SHT = P["shrink"], P.get("shrink_total", P["shrink"])
NK = load(os.path.join(MODEL, "names_ko.json"), {})
try:   # 한글 이름이 없는 선수는 영문으로 나옴 → 로그로 알림
    _pa = load(os.path.join(BACK, "players_all.json"), {})
    _ms = sorted({r["name"] for rows in _pa.values() for r in rows if r["name"] not in NK})
    if _ms: print("한글 이름 없는 선수", len(_ms), _ms[:10])
except Exception: pass
ODDS = load(os.path.join(ODDS_DIR, f"{D}.json"), {}) or {}
SCH = load(os.path.join(BACK, "dbdocs/meta_schedule.json"), {"games": []})["games"]
SCHI = {g["id"]: g for g in SCH}

# ---------- 2) 팀 전력 (시즌·최근 10경기) ----------
DOCS = sorted((json.load(open(f)) for f in glob.glob(os.path.join(BACK, "docs/*.json"))), key=lambda d: d["start"])
ST = load(os.path.join(BACK, "dbdocs/meta_standings.json"), {"teams": {}})["teams"]
PL = load(os.path.join(BACK, "players.json"), {})
def rows(t, docs):
    R = []
    for d in docs:
        if t not in d["teams"]: continue
        o = d["away"] if t == d["home"] else d["home"]; a, b = d["ts"][t], d["ts"][o]
        n = len(d.get("periods", {})); poss = (a["poss"] + b["poss"]) / 2
        R.append(dict(pts=a["pts"], opp=b["pts"], poss=poss, pace=poss * 48 / (48 + 5 * max(0, n - 4)), fga=a["fga"], tpa=a["tpa"], tpm=a["tpm"], fta=a["fta"],
                      tov=a["tov"], oreb=a["oreb"], dreb=a["dreb"], o_fga=b["fga"], o_tpa=b["tpa"], o_tpm=b["tpm"], o_tov=b["tov"], o_oreb=b["oreb"], o_dreb=b["dreb"]))
    return R
def metrics(R):
    s = lambda k: sum(r[k] for r in R); Pp = s("poss") or 1
    return dict(ortg=100 * s("pts") / Pp, drtg=100 * s("opp") / Pp, pace=s("pace") / len(R), ppg=s("pts") / len(R), oppg=s("opp") / len(R),
                tpar=s("tpa") / max(1, s("fga")), tp=s("tpm") / max(1, s("tpa")), o_tpar=s("o_tpa") / max(1, s("o_fga")), o_tp=s("o_tpm") / max(1, s("o_tpa")),
                tovp=100 * s("tov") / Pp, ftov=100 * s("o_tov") / Pp, orebp=100 * s("oreb") / max(1, s("oreb") + s("o_dreb")),
                drebp=100 * s("dreb") / max(1, s("dreb") + s("o_oreb")), ftr=s("fta") / max(1, s("fga")))
TEAMS = [t for t in sorted(ST) if rows(t, DOCS)]
SEA = {t: metrics(rows(t, DOCS)) for t in TEAMS}; L10 = {t: metrics(rows(t, DOCS)[-10:]) for t in TEAMS}
for M in (SEA, L10):
    for t in TEAMS: M[t]["net"] = M[t]["ortg"] - M[t]["drtg"]
HIGH = {"ortg", "net", "ppg", "tp", "ftov", "orebp", "drebp", "ftr", "pace", "tpar"}
KEYS = ["ortg", "drtg", "net", "pace", "ppg", "oppg", "tpar", "tp", "o_tpar", "o_tp", "tovp", "ftov", "orebp", "drebp", "ftr"]
K10 = ["ortg", "drtg", "net", "pace", "ppg", "oppg", "tpar", "tp"]
rk = lambda M, k: {t: i + 1 for i, t in enumerate(sorted(TEAMS, key=lambda t: -M[t][k] if k in HIGH else M[t][k]))}
RK = {k: rk(SEA, k) for k in KEYS}; RK10 = {k: rk(L10, k) for k in K10}
WRK = {t: i + 1 for i, t in enumerate(sorted(TEAMS, key=lambda t: -(ST[t]["w"] / max(1, ST[t]["w"] + ST[t]["l"]))))}
PART = {"knee": "무릎", "hamstring": "햄스트링", "ankle": "발목", "wrist": "손목", "back": "허리", "foot": "발", "groin": "사타구니", "calf": "종아리",
        "shoulder": "어깨", "hip": "고관절", "illness": "질병", "rest": "휴식", "concussion": "뇌진탕", "thumb": "엄지", "finger": "손가락", "hand": "손",
        "elbow": "팔꿈치", "achilles": "아킬레스", "quad": "허벅지", "toe": "발가락", "personal": "개인 사유", "oblique": "옆구리", "abdominal": "복부",
        "neck": "목", "rib": "갈비뼈", "shin": "정강이", "heel": "발뒤꿈치", "adductor": "내전근", "leg": "다리", "pelvis": "골반", "eye": "눈", "nose": "코",
        "face": "얼굴", "head": "머리", "glute": "둔근", "plantar": "족저근막"}
STK = {"Out": "결장", "Day-To-Day": "출전 불투명", "Questionable": "출전 불투명", "Doubtful": "출전 어려움", "Probable": "출전 유력", "Suspension": "징계"}
def note_ko(n):
    m = re.search(r"\(([^)]+)\)", n or ""); part = ""
    if m:
        w = m.group(1).lower(); part = next((v for k, v in PART.items() if k in w), m.group(1))
    low = (n or "").lower()
    say = ("결장 확정" if "ruled out" in low or "will not play" in low or "won't play" in low else "출전 어려움" if "doubtful" in low
           else "출전 불투명" if "questionable" in low or "game-time" in low else "출전 유력" if "probable" in low or "expected to play" in low else "")
    return part, say
def injuries(t):
    d = load(os.path.join(BACK, f"dbdocs/rosters_{t}.json"), {}) or {}; pl = {p["name"]: p for p in PL.get(t, {}).get("players", [])}
    out = []
    for i in d.get("injuries", []):
        if i.get("traded"): continue   # 트레이드로 떠난 선수는 부상 목록이 아니라 이적으로 따로 표시
        part, say = note_ko(i.get("note")); p = pl.get(i["player"]); st = STK.get(i["status"], i["status"])
        flag = "기사상 " + say if say and say != st and not (st == "결장" and say == "결장 확정") else ""
        out.append(dict(n=NK.get(i["player"], i["player"]), st=st, part=part, flag=flag, ret=(i.get("ret") or "")[5:].replace("-", "/"),
                        min=p["min"] if p else 0, pts=p["pts"] if p else 0, rot=bool(p and p["min"] >= 15)))
    out.sort(key=lambda x: -x["min"]); return [i for i in out if i["rot"] or i["min"] > 0 or i["st"] != "결장"][:8]
RW = (load(os.path.join(BACK, "dbdocs/rw_lineups.json"), {}) or {}).get("teams", {})
def _nm(n):
    import unicodedata
    n = unicodedata.normalize("NFKD", n or "").encode("ascii", "ignore").decode().lower()
    n = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", n); return re.sub(r"[^a-z]", "", n)
def _ros(t): return load(os.path.join(BACK, f"dbdocs/rosters_{t}.json"), {}) or {}
def _left(t):   # 화면용: 이번 시즌 이 팀에서 뛰었지만 지금 ESPN 로스터에 없는 선수 전부 (gone 은 최근 30일 기준이라 오래 빠져 있다 트레이드된 선수가 빠짐 — 예: 저운테 머레이)
    d = _ros(t); now = d.get("now") or []
    if len(now) < 8: return set(d.get("gone", []))
    nn = {_nm(x) for x in now}
    return {p["name"] for p in PL.get(t, {}).get("players", []) if _nm(p["name"]) not in nn} | set(d.get("gone", []))
def _find(name):   # 다른 팀 기록에서 선수 찾기 (이적 합류 선수)
    k = _nm(name)
    for tt, v in PL.items():
        for p in v.get("players", []):
            if _nm(p["name"]) == k: return tt, p
    return None, None
def moves(t):
    d = _ros(t); pl = {p["name"]: p for p in PL.get(t, {}).get("players", [])}
    gone = [dict(n=NK.get(x, x), pts=pl[x]["pts"], min=pl[x]["min"]) for x in sorted(set(d.get("gone", [])) | {y for y in _left(t) if pl.get(y, {}).get("min", 0) >= 20}, key=lambda x: -pl.get(x, {}).get("min", 0)) if x in pl]
    new = []
    for x in d.get("new", []):
        ft, p = _find(x)
        if p and ft != t and p["min"] >= 10: new.append(dict(n=NK.get(p["name"], p["name"]), pts=p["pts"], min=p["min"], frm=KO.get(ft, ft)))
    return dict(gone=gone, new=new) if gone or new else None
def proj(t):   # RotoWire 예상/확정 라인업
    r = RW.get(t)
    if not r: return None
    PS = ["PG", "SG", "SF", "PF", "C"]
    return dict(status=r["status"], st=[[pos or PS[i], NK.get(_full(t, n), _full(t, n))] for i, (pos, n, _) in enumerate(r["starters"])], mnp=[[NK.get(_full(t, n), _full(t, n)), tg] for n, tg in r["mnp"]])
def _full(t, n):   # RotoWire 이름 → 우리 기록 이름
    k = _nm(n)
    for p in PL.get(t, {}).get("players", []):
        if _nm(p["name"]) == k: return p["name"]
    ft, p = _find(n); return p["name"] if p else n
RWK = {"OUT": "결장", "OFS": "결장", "SUSP": "결장", "QUES": "출전 불투명", "GTD": "출전 불투명", "Q": "출전 불투명", "DOUBT": "출전 어려움", "D": "출전 어려움", "PROB": "출전 유력", "P": "출전 유력"}
def rw_status(t):   # RotoWire 기준 {우리 이름: 상태} — 선발 예상은 ""(출전)
    r = RW.get(t) or {}; m = {}
    for _, n, _t in r.get("starters", []): m[_full(t, n)] = ""
    for n, tg in r.get("mnp", []): m[_full(t, n)] = RWK.get((tg or "").upper(), tg or "")
    return m
def rw_outs(t):
    r = RW.get(t) or {}
    return [_full(t, n) for n, tg in r.get("mnp", []) if (tg or "").lower().startswith("out")]
def rw_doubt(t):   # RotoWire 출전 불투명 중 평소 12분 이상 뛰는 선수
    r = RW.get(t) or {}; mins = {p["name"]: p["min"] for p in PL.get(t, {}).get("players", [])}
    return [x for x in (_full(t, n) for n, tg in r.get("mnp", []) if (tg or "").upper() in ("GTD", "QUES", "Q", "DOUBT", "D")) if mins.get(x, 0) >= 12]
_DOCS = None
def _docs():
    global _DOCS
    if _DOCS is None:
        import glob
        _DOCS = []
        for f in glob.glob(os.path.join(BACK, "docs", "*.json")):
            try:
                x = json.load(open(f))
                if isinstance(x.get("ps"), dict) and x.get("score"): _DOCS.append(x)
            except Exception: pass
        _DOCS.sort(key=lambda x: x["date"])
    return _DOCS
def joined(t):
    """이번 시즌 다른 팀에서 뛰다가 최근 45일 안에 이 팀으로 와서 이미 뛴 선수 — 합류 후 경기 수와 그 경기 팀 성적(같이 뛴 기록 확인용)"""
    by = {}
    for x in _docs():
        for tm in (x["home"], x["away"]):
            for p in x["ps"].get(tm) or []:
                if p.get("played") and p.get("min", 0) > 0: by.setdefault(p["n"], []).append((x["date"], tm, x))
    last = max([x["date"] for x in _docs()] or ["2000-01-01"])
    cut = (dt.date.fromisoformat(last) - dt.timedelta(days=45)).isoformat()
    out = []
    for n, L in by.items():
        mine = [r for r in L if r[1] == t]; other = [r for r in L if r[1] != t]
        if not mine or not other or mine[0][0] < cut or other[-1][0] > mine[0][0]: continue
        w = sum(1 for d_, tm, x in mine if x["score"][tm] > x["score"][x["away"] if x["home"] == tm else x["home"]])
        g = [dict(d=d_[5:].replace("-", "/"), opp=KO.get(x["away"] if x["home"] == tm else x["home"], ""), sc=f'{x["score"][tm]}-{x["score"][x["away"] if x["home"] == tm else x["home"]]}',
                  pts=next(p["pts"] for p in x["ps"][tm] if p["n"] == n), st=next(p.get("starter") for p in x["ps"][tm] if p["n"] == n)) for d_, tm, x in mine[-5:]]
        out.append(dict(n=NK.get(n, n), frm=KO.get(other[-1][1], other[-1][1]), since=mine[0][0][5:].replace("-", "/"), gp=len(mine), w=w, l=len(mine) - w, games=g))
    return out or None
def players(t):
    gone = _left(t)
    ps = [p for p in PL.get(t, {}).get("players", []) if p["min"] >= 12 and p["name"] not in gone]
    for x in _ros(t).get("new", []):   # 이적 합류 선수는 이전 팀 기록으로
        ft, p = _find(x)
        if p and ft != t and p["min"] >= 12:
            st_ = next((i["status"] for i in _ros(t).get("injuries", []) if _nm(i["player"]) == _nm(x) and not i.get("traded")), None)
            ps.append(dict(p, status=st_, _from=ft))
    ps = sorted(ps, key=lambda p: -p["min"])[:9]
    rws = rw_status(t)
    r = []
    for p in ps:
        if p["name"] in rws:   # RotoWire가 더 최신 — 상태를 덮어씀
            k = {v: k for k, v in STK.items()}; p = dict(p, status={"결장": "Out", "출전 불투명": "Questionable", "출전 어려움": "Doubtful", "출전 유력": "Probable"}.get(rws[p["name"]]) if rws[p["name"]] else None)
        l3 = p.get("last3") or {}
        r.append(dict(n=NK.get(p["name"], p["name"]), pos=p.get("pos", ""), min=p["min"], pts=p["pts"], reb=p["reb"], ast=p["ast"], tpa=p["tpa"],
                      tp=round(100 * (p["tp"] or 0)), ts=round(100 * (p["ts"] or 0)), usg=p.get("usg"), tov=p["tov"], l3=l3.get("pts"), l3m=l3.get("min"),
                      st=(STK.get(p.get("status"), "") if p.get("status") else "") + (" · 이적 합류" if p.get("_from") and p.get("status") else "이적 합류" if p.get("_from") else "")))
    return r
def h2h(a, h):
    return [f"{d['date'][5:].replace('-', '/')} {d['away']} {d['score'][d['away']]} @ {d['home']} {d['score'][d['home']]}" for d in DOCS if set(d["teams"]) == {a, h}]
PREV = (load(os.path.join(BACK, "prev_season.json"), {}) or {}).get("rows", [])
def h2h_prev(a, h):   # 지난 시즌 두 팀 맞대결 [날짜, 원정, 원정점수, 홈, 홈점수, 구분(2 정규/3 PO)]
    return [[r[0], r[2], r[4], r[1], r[3], r[5]] for r in PREV if {r[1], r[2]} == {a, h}]
r1 = lambda k, v: round(v, 3 if k in ("tpar", "tp", "o_tpar", "o_tp", "ftr") else 1)
def team(t, f):
    if not _VEN: venue_rank()
    s = ST.get(t, {"w": 0, "l": 0, "hw": 0, "hl": 0, "aw": 0, "al": 0, "last": "", "streak": "", "diff": 0})
    return dict(k=t, n=KO.get(t, t), rec=f"{s['w']}-{s['l']}", home=f"{s['hw']}-{s['hl']}", away=f"{s['aw']}-{s['al']}", last=s.get("last", ""), diff=s.get("diff", 0),
                wrk=WRK.get(t), sched="백투백" if f.get("b2b") else f"{f.get('rest', 1)}일 휴식",
                sea={k: r1(k, SEA[t][k]) for k in KEYS} if t in SEA else None, l10={k: r1(k, L10[t][k]) for k in K10} if t in L10 else None,
                rk={k: RK[k][t] for k in KEYS} if t in SEA else None, rk10={k: RK10[k][t] for k in K10} if t in L10 else None,
                ply=players(t), inj=injuries(t), nick=NICK.get(t, ''), moves=moves(t), proj=proj(t), joined=joined(t),
                vs=venue(t), load=load_info(t),
                roster={p['name']: [NK.get(p['name'], p['name']), p['min'], p['pts'], p.get('pos', '')] for p in PL.get(t, {}).get('players', []) if p.get('g') and p['name'] not in _left(t)})

# ---------- 2b) 라인업이 비슷한 경기 표본 (오늘 결장자가 똑같이 빠진 경기) ----------
def played(d, t, name):
    return any(p["n"] == name and p.get("played") and (p.get("min") or 0) > 0 for p in (d.get("ps") or {}).get(t, []))
def espn_outs(t):
    d = load(os.path.join(BACK, f"dbdocs/rosters_{t}.json"), {}) or {}
    return [i["player"] for i in d.get("injuries", []) if i.get("status") == "Out"]
def espn_doubt(t):   # 출전 불투명(데이 투 데이) 중 평소 12분 이상 뛰는 선수
    d = load(os.path.join(BACK, f"dbdocs/rosters_{t}.json"), {}) or {}
    mins = {p["name"]: p["min"] for p in PL.get(t, {}).get("players", [])}
    return [i["player"] for i in d.get("injuries", []) if i.get("status") == "Day-To-Day" and mins.get(i["player"], 0) >= 12]
def lineup_pattern(t, outs):
    outs = list(dict.fromkeys(list(outs) + [o for o in espn_outs(t) if any(p["name"] == o and p["min"] >= 12 for p in PL.get(t, {}).get("players", []))]))
    core = [p["name"] for p in sorted(PL.get(t, {}).get("players", []), key=lambda p: -p["min"])[:5] if p["name"] not in outs]
    games = [d for d in DOCS if t in d["teams"] and all(not played(d, t, o) for o in outs) and all(played(d, t, c) for c in core[:3])]
    if not games: return None
    o = lambda d: d["away"] if t == d["home"] else d["home"]
    qf = [[d["periods"].get(str(q), {}).get(t, 0) for d in games] for q in (1, 2, 3, 4)]
    qa = [[d["periods"].get(str(q), {}).get(o(d), 0) for d in games] for q in (1, 2, 3, 4)]
    avg = lambda x: round(sum(x) / len(x), 1)
    return dict(n=len(games), outs=[NK.get(x, x) for x in outs], core=[NK.get(x, x) for x in core[:3]],
                qf=[avg(x) for x in qf], qa=[avg(x) for x in qa], pf=avg([d["score"][t] for d in games]), pa=avg([d["score"][o(d)] for d in games]),
                w=sum(1 for d in games if d["score"][t] > d["score"][o(d)]), last=[f"{d['date'][5:].replace('-', '/')} {'vs' if d['home'] == t else '@'} {o(d)} {d['score'][t]}-{d['score'][o(d)]}" for d in games[-5:]])

QBW = load(os.path.join(MODEL, "qblend.json"), {}) or {}
def adj_outs(g, t):
    """오늘 결장으로 보는 선수 (모델 보정에 쓴 결장 + ESPN 결장 확정 중 출전시간 12분 이상)"""
    base = [re.match(r"(.+?) 결장", w).group(1) for w in ((g.get("adj") or {}).get(t, {}).get("why") or []) if re.match(r"(.+?) 결장", w)]
    return list(dict.fromkeys(base + [o for o in espn_outs(t) if any(p["name"] == o and p["min"] >= 12 for p in PL.get(t, {}).get("players", []))]))
def qround(f): return None if f is None else dict(t=[round(x, 1) for x in f[0]], m=[round(x, 1) for x in f[1]])
def quarter_blend(g, k, hv, tv):
    """쿼터별 합성: 시뮬 쿼터 평균 + 비슷한 경기 패턴(라인업·팀 습관·기준점·맞대결). 채택된 재료만 쿼터 모양을 조정."""
    sim = {"t": [float(zm(f"{k}|q{i}_t", f"q{i}").mean()) for i in (1, 2, 3, 4)], "m": [float(zm(f"{k}|q{i}_m", f"q{i}").mean()) for i in (1, 2, 3, 4)]}
    docs_ = [d for d in DOCS if str(d.get("eid")) != str(g.get("eid")) and d.get("periods") and len(d["periods"]) >= 4]
    F = qblend.feats(docs_, g["home"], g["away"], hv, tv, adj_outs(g, g["home"]), adj_outs(g, g["away"]), PL)
    nt, nm = qblend.apply(sim["t"], sim["m"], F, QBW)
    for i in range(4):
        QSH[f"{k}|q{i+1}_t"] = nt[i] - sim["t"][i]; QSH[f"{k}|q{i+1}_m"] = nm[i] - sim["m"][i]
    QSH[f"{k}|h1_t"] = QSH[f"{k}|q1_t"] + QSH[f"{k}|q2_t"]; QSH[f"{k}|h2_t"] = QSH[f"{k}|q3_t"] + QSH[f"{k}|q4_t"]
    QSH[f"{k}|h1_m"] = QSH[f"{k}|q1_m"] + QSH[f"{k}|q2_m"]; QSH[f"{k}|h2_m"] = QSH[f"{k}|q3_m"] + QSH[f"{k}|q4_m"]
    ad = {x: bool((QBW.get(x) or {}).get("adopted")) for x in ("t", "m")}
    return dict(sim=dict(t=[round(x, 1) for x in sim["t"]], m=[round(x, 1) for x in sim["m"]]), out=dict(t=[round(x, 1) for x in nt], m=[round(x, 1) for x in nm]),
                lp=qround(F.get("lp")), tm=qround(F.get("tm")), ln=qround(F.get("ln")), hh=qround(F.get("hh")),
                n=dict(lp=list(F.get("n_lp") or []), ln=F.get("n_ln"), hh=F.get("n_hh")), adopt=ad,
                w={x: (QBW.get(x) or {}).get("w") for x in ("t", "m") if ad[x]})

# ---------- 3) 모델 + 라인 ----------
def am2dec(x):
    try: x = float(x)
    except (TypeError, ValueError): return None
    return round(1 + x / 100, 2) if x > 0 else round(1 + 100 / abs(x), 2)
def cover(m, l):
    v = m + l; w = int((v > 0).sum()); lo = int((v < 0).sum()); return w / max(1, w + lo)
def over(t, l):
    w = int((t > l).sum()); lo = int((t < l).sum()); return w / max(1, w + lo)
PICK_START = "2026-12-04"   # 이 날짜 경기부터 픽 제공. 규칙: 핸디 = 시뮬 모델 확률이 높은 쪽(보정 전), 언오버 = 픽 모델(pickml, 결과로 직접 학습) 확률이 높은 쪽 (rule "ml1", 12/07부터). rule "hi" = 둘 다 시뮬 높은 쪽. 12/04~12/05 확정 픽은 낮은 쪽 규칙이었음 (pick.rule 없음 = 낮은 쪽)
PICK_FIX_H = 3              # 경기 시작 3시간 전부터 픽 확정(그 뒤로는 바뀌지 않음), 그 전에는 잠정
_pf = load(os.path.join(DATA, f"{D}.json"), {}) or {}
PREVPK = {x["id"]: (x.get("m") or {}).get("pick") for x in _pf.get("nba", [])}
from build_rules import ah_rule
def _snap(lines, ctx):   # 확정할 때의 라인·결장·불투명 명단 (바뀜 근거 비교용)
    ctx = ctx or {}
    return dict(hv=lines.get("hv"), tv=lines.get("tv"), src=lines.get("src"),
                outs={k: sorted(v) for k, v in (ctx.get("outs") or {}).items()}, doubt={k: sorted(v) for k, v in (ctx.get("doubt") or {}).items()})
def _reasons(sn, lines, ctx, key):
    """확정 때와 지금을 비교한 바뀜 근거. key: ah(핸디)/ou(언오버)"""
    R = []
    if key == "ah" and sn.get("hv") is not None and lines.get("hv") is not None and sn["hv"] != lines["hv"]: R.append(f"핸디 라인 변동 (홈 {sn['hv']:+g} → {lines['hv']:+g})")
    if key == "ou" and sn.get("tv") is not None and lines.get("tv") is not None and sn["tv"] != lines["tv"]: R.append(f"총점 라인 변동 ({sn['tv']:g} → {lines['tv']:g})")
    now = _snap(lines, ctx)
    for nm, lab in (("outs", "결장"), ("doubt", "출전 불투명")):
        if nm not in sn: continue
        for side in ("home", "away"):
            a, b = set(sn[nm].get(side) or []), set(now[nm].get(side) or [])
            if a != b:
                ch = [f"+{NK.get(x, x)}" for x in sorted(b - a)] + [f"−{NK.get(x, x)}" for x in sorted(a - b)]
                R.append(f"{lab} 변동 ({', '.join(ch)})")
    return R
def _regs(t):   # 평소 22분 이상 뛰는 선수 (트레이드로 나간 선수 제외)
    gone = _left(t)
    return [p for p in PL.get(t, {}).get("players", []) if p["min"] >= 22 and p["name"] not in gone]
_VEN = {}
def _ply(d, t): return {_nm(x["n"]) for x in d["ps"].get(t, []) if x.get("played") and (x.get("min") or 0) > 0}
def _vrec(L, t):
    if not L: return None
    o = lambda d: d["away"] if d["home"] == t else d["home"]; mg = [d["score"][t] - d["score"][o(d)] for d in L]
    return dict(w=sum(1 for x in mg if x > 0), l=sum(1 for x in mg if x < 0), m=round(sum(mg) / len(mg), 1),
                pf=round(sum(d["score"][t] for d in L) / len(L), 1), pa=round(sum(d["score"][o(d)] for d in L) / len(L), 1))
def _gtxt(pf, pa, miss, S_):
    """한 경기를 한 줄로: 누가 없었는데 / 크게·접전 / 득점·실점이 평소보다 어땠는지."""
    mg = pf - pa; big = abs(mg) >= 10; close = abs(mg) <= 5; who = "·".join(miss)
    sc = (f", 득점은 평소보다 적었지만({pf}점)" if mg > 0 else f", 득점이 막힘({pf}점)") if pf <= S_["pf"] - 5 else (f", 평소보다 많이 넣음({pf}점)" if pf >= S_["pf"] + 5 else "")
    dc = (f", 실점이 많았음({pa}점)" if pa >= S_["pa"] + 5 else f", 수비는 잘 버팀({pa}점 실점)" if pa <= S_["pa"] - 5 else "")
    if mg > 0:
        head = (f"{who} 없이도 " if miss else "주전 다 뛰고 ") + ("크게 이김" if big else f"{mg}점 차 접전 끝에 이김" if close else f"{mg}점 차로 이김")
        return head + sc + (dc if not sc else "")
    head = (f"{who} 빠지고 " if miss else "주전 다 뛰고도 ") + ("크게 짐" if big else f"{-mg}점 차로 크게 지진 않음" if close else f"{-mg}점 차로 짐")
    return head + (dc or sc)
def _gwhy(d, t, o):
    """그 경기를 가른 기록: 3점·리바운드·턴오버·페인트존·자유투 차이 중 점수로 환산해 큰 것 두 개."""
    ts = d.get("ts") or {}
    if t not in ts or o not in ts: return []
    a, b = ts[t], ts[o]; g = lambda x, k: x.get(k) or 0
    F = [("3점", (g(a, "tpm") - g(b, "tpm")) * 3, f"3점 {g(a, 'tpm')}-{g(b, 'tpm')}개"),
         ("리바운드", ((g(a, "oreb") + g(a, "dreb")) - (g(b, "oreb") + g(b, "dreb"))) * 1.1, f"리바운드 {g(a, 'oreb') + g(a, 'dreb')}-{g(b, 'oreb') + g(b, 'dreb')}"),
         ("턴오버", (g(b, "tov") - g(a, "tov")) * 1.2, f"턴오버 {g(a, 'tov')}-{g(b, 'tov')}"),
         ("페인트존", g(a, "paint") - g(b, "paint"), f"페인트존 {int(g(a, 'paint'))}-{int(g(b, 'paint'))}"),
         ("자유투", g(a, "ftm") - g(b, "ftm"), f"자유투 {g(a, 'ftm')}-{g(b, 'ftm')}")]
    win = (d["score"][t] > d["score"][o]); F = sorted(F, key=lambda x: -x[1] if win else x[1])
    return [x[2] + (" 우위" if (x[1] > 0) else " 열세") for x in F[:2] if abs(x[1]) >= 3]
def _oinfo(o):
    """그 상대가 어떤 팀인지: 지금 성적, 공격·수비 순위."""
    st = ST.get(o) or {}; rk = {k: RK[k][o] for k in ("ortg", "drtg", "net") if k in RK and o in RK[k]} if o in SEA else {}
    return dict(rec=f"{st.get('w', 0)}-{st.get('l', 0)}", net_rk=rk.get("net"), o_rk=rk.get("ortg"), d_rk=rk.get("drtg"))
def load_info(t):
    """직전 경기 주전 출전시간 vs 시즌 평균 (백투백·짧은 휴식 때 출전시간 관리 확인용)."""
    G = [d for d in DOCS if t in d["teams"] and d.get("status") == "closed" and isinstance(d.get("ps"), dict)]
    if not G: return None
    d = G[-1]; PS = _pseason(); L = []
    for x in d["ps"].get(t, []):
        if not x.get("played") or not x.get("min"): continue
        q = PS.get(_nm(x["n"]))
        if x.get("starter") or (x.get("min") or 0) >= 30:
            L.append([NK.get(x["n"], x["n"]), int(x["min"]), q["min"] if q else None])
    L.sort(key=lambda r: -r[1])
    tot = sum(r[1] for r in L if r[2]) - sum(r[2] for r in L if r[2])
    ot = sum((x.get("min") or 0) for x in d["ps"].get(t, [])) > 250
    return dict(d=d["date"][5:], opp=KO.get(d["away"] if d["home"] == t else d["home"]), pl=L[:6], over=round(tot), ot=ot, mx=max((r[1] for r in L), default=0))
def venue_today(V, outs, dbt):
    """오늘 결장·불투명 선수마다: 이번 시즌 그 선수 없는 경기 기록, 없으면 '빠진 적이 없어 모른다'."""
    if not V: return []
    key = lambda x: _nm(x)
    O = {key(x) for x in outs}; D = {key(x) for x in dbt}; L = []
    for p in V["on"]:
        st = "결장" if key(p["en"]) in O or key(p["n"]) in O else "출전 불투명" if key(p["en"]) in D or key(p["n"]) in D else None
        if not st: continue
        wo = p.get("wo")
        if wo and wo["w"] + wo["l"]:
            L.append(f"{p['n']} {st} — 이번 시즌 {p['n']} 없는 경기 {wo['w']}승 {wo['l']}패(득실 {wo['m']:+}), 뛴 경기 {p['w']['w']}승 {p['w']['l']}패(득실 {p['w']['m']:+})")
        else:
            L.append(f"{p['n']} {st} — 이번 시즌 빠진 경기가 없어서 없을 때 어떤지는 기록으로 모름 (뛴 경기 {p['w']['w']}승 {p['w']['l']}패)")
    return L
def venue(t):
    """12/20 이번 시즌만: 홈·원정 득실, 주전 유무별 승패, 최근 10경기(이긴 경기·진 경기 모두 누가 빠졌는지, 다득점·다실점)."""
    if t in _VEN: return _VEN[t]
    G = [d for d in DOCS if t in d["teams"] and d.get("status") == "closed" and d.get("score") and isinstance(d.get("ps"), dict)]
    if len(G) < 5: _VEN[t] = None; return None
    o = lambda d: d["away"] if d["home"] == t else d["home"]
    H = _vrec([d for d in G if d["home"] == t], t); A = _vrec([d for d in G if d["away"] == t], t); S_ = _vrec(G, t)
    R = sorted(_regs(t), key=lambda p: -p["pts"]); nm = lambda p: NK.get(p["name"], p["name"]); on = []; first = {}
    for p in R:
        n = _nm(p["name"]); ds = [d for d in G if n in _ply(d, t)]
        if not ds: continue
        first[n] = ds[0]["start"]; wo = [d for d in G if d["start"] >= first[n] and n not in _ply(d, t)]
        on.append(dict(en=p["name"], n=nm(p), pos=p.get("pos", ""), pts=round(p["pts"], 1), reb=round(p["reb"], 1), w=_vrec(ds, t), wo=_vrec(wo, t)))
    last = []
    for d in G[-10:]:
        pf, pa = d["score"][t], d["score"][o(d)]; pl = _ply(d, t)
        miss = [nm(p) for p in R if _nm(p["name"]) in first and first[_nm(p["name"])] <= d["start"] and _nm(p["name"]) not in pl]
        typ = ("수비 붕괴" if pa >= S_["pa"] + 5 else "공격 침묵" if pf <= S_["pf"] - 5 else "") if pf < pa else ("공격으로 이김" if pf >= S_["pf"] + 5 else "수비로 이김" if pa <= S_["pa"] - 5 else "")
        last.append(dict(d=d["date"][5:], opp=KO.get(o(d), o(d)), ha="홈" if d["home"] == t else "원정", sc=f"{pf}-{pa}", w=pf > pa, typ=typ, miss=miss,
                         txt=_gtxt(pf, pa, miss, S_), why=_gwhy(d, t, o(d)), opp_info=_oinfo(o(d))))
    _VEN[t] = dict(all=S_, home=H, away=A, on=on, last=last); return _VEN[t]
def venue_rank():
    ts = sorted({t for d in DOCS for t in d["teams"]}); V = {t: venue(t) for t in ts}
    for k in ("home", "away"):
        L = sorted([t for t in ts if V[t] and V[t][k]], key=lambda t: -V[t][k]["m"])
        for i, t in enumerate(L): V[t][k]["rk"] = i + 1
def _regs_now(t):   # 12/21: 검증 때와 같은 기준 — 최근 10경기 중 4경기 이상 뛴 22분+ 선수만 (오래 빠진 선수는 이미 팀 성적·라인에 반영돼 결장 근거로 안 셈)
    G = [d for d in DOCS if t in d["teams"] and d.get("status") == "closed" and isinstance(d.get("ps"), dict)][-10:]
    cnt = {}
    for d in G:
        for x in d["ps"].get(t, []):
            if x.get("played") and (x.get("min") or 0) > 0: cnt[_nm(x["n"])] = cnt.get(_nm(x["n"]), 0) + 1
    return [p for p in _regs(t) if cnt.get(_nm(p["name"]), 0) >= 4]
_PS = {}
def _pseason():
    """이번 시즌 선수 전체 기록(이적 전 팀 포함) + 포지션별 리그 순위 (10경기·20분 이상)."""
    if _PS: return _PS
    A = {}
    for d in DOCS:
        if d.get("status") != "closed" or not isinstance(d.get("ps"), dict): continue
        for tm, L in d["ps"].items():
            for x in L:
                if not (x.get("played") and (x.get("min") or 0) > 0): continue
                q = A.setdefault(_nm(x["n"]), dict(n=x["n"], pos=(x.get("pos") or "")[:1], gp=0, min=0., pts=0., reb=0., ast=0., stl=0., blk=0., tpm=0., tpa=0., fgm=0., fga=0., tov=0., teams=[]))
                q["gp"] += 1
                for k in ("min", "pts", "ast", "stl", "blk", "tpm", "tpa", "fgm", "fga", "tov"): q[k] += x.get(k) or 0
                q["reb"] += (x.get("reb") or 0); q["pos"] = (x.get("pos") or q["pos"])[:1]
                if not q["teams"] or q["teams"][-1] != tm: q["teams"].append(tm)
    for q in A.values():
        g = q["gp"]
        q["tp"] = round(q["tpm"] / q["tpa"] * 100, 1) if q["tpa"] else None   # 평균을 반올림하기 전에 계산
        for k in ("min", "pts", "reb", "ast", "stl", "blk", "tpm", "tov"): q[k] = round(q[k] / g, 1)
        q["fg"] = round(q["fgm"] / q["fga"] * 100, 1) if q["fga"] else None
    Q = [q for q in A.values() if q["gp"] >= 10 and q["min"] >= 20]
    grp = lambda p: "가드" if p == "G" else "센터" if p == "C" else "포워드"
    for gname in ("가드", "포워드", "센터"):
        L = [q for q in Q if grp(q["pos"]) == gname]
        for k in ("pts", "ast", "reb", "stl", "blk"):
            for i, q in enumerate(sorted(L, key=lambda q: -q[k])): q.setdefault("rk", {})[k] = [i + 1, len(L)]
    for i, q in enumerate(sorted(Q, key=lambda q: -q["pts"])): q.setdefault("rk", {})["lg_pts"] = [i + 1, len(Q)]
    for q in A.values(): q["grp"] = grp(q["pos"])
    _PS.update(A); return _PS
_TD = {}
def team_def():
    """팀 수비 스타일: 상대 3점 시도 비중·성공률, 페인트존 실점, 턴오버 유도, 공격 리바운드 허용 — 30팀 순위(1=가장 적게 허용/가장 많이 뺏음)."""
    if _TD: return _TD
    S = {}
    for d in DOCS:
        if d.get("status") != "closed" or not isinstance(d.get("ts"), dict) or len(d["ts"]) != 2: continue
        a, b = list(d["ts"])
        for me, op in ((a, b), (b, a)):
            o = d["ts"][op]; q = S.setdefault(me, dict(g=0, tpa=0, fga=0, tpm=0, paint=0, tov=0, oreb=0, pts=0))
            q["g"] += 1; q["tpa"] += o.get("tpa", 0); q["fga"] += o.get("fga", 0); q["tpm"] += o.get("tpm", 0); q["paint"] += o.get("paint", 0) or 0
            q["tov"] += o.get("tov", 0); q["oreb"] += o.get("oreb", 0); q["pts"] += o.get("pts", 0)
    V = {t: dict(o3r=q["tpa"] / q["fga"], o3p=q["tpm"] / q["tpa"] if q["tpa"] else 0, opaint=q["paint"] / q["g"], ftov=q["tov"] / q["g"], ooreb=q["oreb"] / q["g"]) for t, q in S.items() if q["g"] >= 5}
    for k, rev in (("o3r", False), ("o3p", False), ("opaint", False), ("ftov", True), ("ooreb", False)):
        for i, t in enumerate(sorted(V, key=lambda t: -V[t][k] if rev else V[t][k])): V[t][k + "_rk"] = i + 1
    for t in V:
        v = V[t]; V[t] = dict(o3r=round(v["o3r"] * 100, 1), o3r_rk=v["o3r_rk"], o3p=round(v["o3p"] * 100, 1), o3p_rk=v["o3p_rk"], opaint=round(v["opaint"], 1), opaint_rk=v["opaint_rk"],
                              ftov=round(v["ftov"], 1), ftov_rk=v["ftov_rk"], ooreb=round(v["ooreb"], 1), ooreb_rk=v["ooreb_rk"])
    _TD.update(V); return _TD
def scout(t, outs):
    """포지션별(1~5번) 오늘 선발 평가 — 이적 선수도 시즌 전체(이전 팀 포함) 기록과 포지션 리그 순위."""
    PS = _pseason(); on = {_nm(x) for x in outs}; r = RW.get(t); slots = []
    if r:
        mp = {"PG": 1, "SG": 2, "SF": 3, "PF": 4, "C": 5, "G": 2, "F": 3}
        for i, (ps_, n, _) in enumerate(r["starters"]): slots.append((mp.get(ps_, i + 1), _nm(_full(t, n)), n))
    else:
        G = [d for d in DOCS if t in d["teams"] and d.get("status") == "closed" and isinstance(d.get("ps"), dict)]
        if not G: return None
        st = [x for x in G[-1]["ps"].get(t, []) if x.get("starter")]
        gs = sorted([x for x in st if (x.get("pos") or "")[:1] == "G"], key=lambda x: -(PS.get(_nm(x["n"]), {}).get("ast") or 0))
        fs = sorted([x for x in st if (x.get("pos") or "")[:1] == "F"], key=lambda x: (PS.get(_nm(x["n"]), {}).get("reb") or 0))
        cs = [x for x in st if (x.get("pos") or "")[:1] == "C"]
        order = gs + fs + cs
        slots = [(i + 1, _nm(x["n"]), x["n"]) for i, x in enumerate(order[:5])]
    out = []
    for sl, key, raw in slots:
        q = PS.get(key)
        if not q: out.append(dict(s=sl, n=NK.get(raw, raw), na=True)); continue
        frm = [KO.get(x, x) for x in q["teams"][:-1]] if len(q["teams"]) > 1 else []
        out.append(dict(s=sl, n=NK.get(q["n"], q["n"]), out=key in on, gp=q["gp"], min=q["min"], pts=q["pts"], reb=q["reb"], ast=q["ast"], stl=q["stl"], blk=q["blk"], tp=q["tp"], fg=q["fg"],
                        grp=q["grp"], rk=q.get("rk"), frm=frm))
    stt = str((r or {}).get("status", ""))
    return dict(src=("로토와이어 " + ("확정" if ("onfirm" in stt or "확정" in stt) else "예상") + " 선발") if r else "직전 경기 선발", slots=out)
def lineup_struct(t, outs):
    """12/21 구조 분석(두 시즌 검증): 오늘 선발 기준 1번 조율(가드 선발 중 최근 10경기 어시스트 최다)과 앞선 이름값(가드 선발 상위 2명 득점+1.5×어시스트)."""
    G = [d for d in DOCS if t in d["teams"] and d.get("status") == "closed" and isinstance(d.get("ps"), dict)][-10:]
    if len(G) < 5: return None
    P = {}
    for d in G:
        for x in d["ps"].get(t, []):
            if x.get("played") and (x.get("min") or 0) > 0:
                q = P.setdefault(_nm(x["n"]), [x["n"], 0, 0., 0., ""]); q[1] += 1; q[2] += x.get("pts", 0); q[3] += x.get("ast", 0); q[4] = (x.get("pos") or q[4] or "")[:1]
    av = {k: (v[0], v[2] / v[1], v[3] / v[1]) for k, v in P.items() if v[1] >= 2}
    pos = {k: v[4] for k, v in P.items() if v[4]}   # 박스스코어 포지션(트레이드로 온 선수도 있음)
    pos.update({_nm(p["name"]): (p.get("pos") or "")[:1] for p in PL.get(t, {}).get("players", []) if p.get("pos") and _nm(p["name"]) not in pos})
    r = RW.get(t); on = {_nm(x) for x in outs}
    if r: st = [_nm(_full(t, n)) for _, n, _ in r["starters"]]
    else:
        last = [x for x in G[-1]["ps"].get(t, []) if x.get("starter")]; st = [_nm(x["n"]) for x in last]
    st = [n for n in st if n in av and n not in on]
    gs = [n for n in st if pos.get(n) == "G"]
    if not gs: return None
    pg = max(gs, key=lambda n: av[n][2]); bc = sorted(gs, key=lambda n: -(av[n][1] + 1.5 * av[n][2]))[:2]
    ko = lambda n: NK.get(av[n][0], av[n][0])
    return dict(pg=[ko(pg), round(av[pg][2], 1)], bc=round(sum(av[n][1] + 1.5 * av[n][2] for n in bc), 1), bcn=[ko(n) for n in bc])
_GJ = load(os.path.join(MODEL, "guards.json"), {}) or {}; GUARDS = _GJ.get("teams", {}); GTDEF = _GJ.get("tdef", {})
def guard_view(t, on):   # 오늘 1번·2번(로토와이어 예상 순서, 없으면 주전) 유형·지표 — model/guards.json
    e = GUARDS.get(t)
    if not e: return None
    out = {}
    for sl in ("pg", "sg"):
        m = ((e.get("today_p") or {}).get(sl)) or e.get(sl)
        tn = (e.get("today") or {}).get(sl)
        if tn and m and _nm(m["n"]) != _nm(tn) and e.get(sl) and _nm(e[sl]["n"]) == _nm(tn): m = e[sl]
        if not m: continue
        out[sl] = {k: m.get(k) for k in ("n", "type", "gp", "mpg", "pts", "ast", "tov", "ato", "astp", "usg", "tovp", "ts", "efg", "tpar", "tp", "ftr", "stl36", "tov36", "pts36", "ast36", "pm36", "good", "bad", "l10", "style")}
        out[sl]["ko"] = NK.get(m["n"], m.get("ko") or m["n"]); out[sl]["out"] = _nm(m["n"]) in on
    out["tdef"] = GTDEF.get(t)
    return out
_TSJ = load(os.path.join(MODEL, "teamstyle.json"), {}) or {}; TSTY = _TSJ.get("teams", {})
def style_mu(h, a, NH, NA):   # 팀 성향 상성 (검증 전 · 참고) — 한쪽 공격 vs 다른 쪽 수비
    out = []
    for at, dt, an, dn, side in ((h, a, NH, NA, "h"), (a, h, NA, NH, "a")):
        A, D = TSTY.get(at), TSTY.get(dt)
        if not A or not D: continue
        ar, dr, am, dm = A["rk"], D["rk"], A["m"], D["m"]; o = "a" if side == "h" else "h"
        if ar["ast3"] <= 10 and (dr["o_three_fg"] <= 10 or dr["o_ast3"] <= 10): out.append(dict(adv=side, t=f"{an}의 패스로 만드는 3점(어시스트 3점 비중 {am['ast3']*100:.0f}%, {ar['ast3']}위)이 {dn}의 헐렁한 외곽(상대 3점 {dm['o_three_fg']*100:.0f}%)과 맞물림"))
        elif ar["ast3"] <= 10 and dr["o_three_fg"] >= 21: out.append(dict(adv=o, t=f"{an}의 패스로 만드는 3점을 {dn} 외곽 수비(상대 3점 {dm['o_three_fg']*100:.0f}%)가 잘 막는 편"))
        if ar["three"] <= 10 and dr["o_three_fg"] >= 21 and ar["ast3"] > 10: out.append(dict(adv=o, t=f"{J(an, '은', '는')} 3점 위주인데 {dn} 외곽 수비가 좋음(상대 3점 {dm['o_three_fg']*100:.0f}%)"))
        if (ar["rim"] <= 10 or ar["drive"] <= 10) and dr["o_rim_fg"] >= 21: out.append(dict(adv=o, t=f"{an}의 골밑·돌파 공략이 {dn} 골밑 수비(상대 골밑 성공률 {dm['o_rim_fg']*100:.0f}%)에 막힐 수 있음"))
        elif (ar["rim"] <= 10 or ar["drive"] <= 10) and dr["o_rim_fg"] <= 10: out.append(dict(adv=side, t=f"{an}의 골밑·돌파 공략이 {dn}의 약한 골밑 수비(상대 골밑 성공률 {dm['o_rim_fg']*100:.0f}%)에 먹힘"))
        if ar["tr"] <= 10 and (dr["o_tr"] <= 10 or dr["tov100"] <= 10): out.append(dict(adv=side, t=f"{an} 속공 기회가 많을 것 — {dn}의 " + " · ".join(x for x in (("전환 수비가 약함" if dr["o_tr"] <= 10 else ""), ("턴오버가 많음" if dr["tov100"] <= 10 else "")) if x)))
        if ar["pb"] <= 10 and dr["o_orebp"] <= 10: out.append(dict(adv=side, t=f"{an}의 공격 리바운드·풋백(경기당 {am['pb']}번)이 {dn}의 약한 박스아웃(상대 공격 리바운드 {dm['o_orebp']*100:.0f}% 허용)과 맞물림"))
        if dr["stl100"] <= 8 and ar["tov100"] <= 10: out.append(dict(adv=o, t=f"{dn}의 압박 수비(스틸 {dm['stl100']}개, {dr['stl100']}위)가 {an}의 많은 턴오버와 맞물림 — 경기 흐름은 {dn} 쪽, 다만 시장도 이걸 크게 반영하는 편"))
    hq, aq = (TSTY.get(h) or {}).get("m", {}).get("q"), (TSTY.get(a) or {}).get("m", {}).get("q")
    if hq and aq:
        for i, lab in ((0, "1쿼터"), (2, "3쿼터"), (3, "4쿼터")):
            if hq[i] >= 2 and aq[i] <= -1: out.append(dict(adv="h", t=f"{lab} 흐름: {J(NH, '은', '는')} {lab} 평균 {hq[i]:+.1f}, {J(NA, '은', '는')} {aq[i]:+.1f}"))
            elif aq[i] >= 2 and hq[i] <= -1: out.append(dict(adv="a", t=f"{lab} 흐름: {J(NA, '은', '는')} {lab} 평균 {aq[i]:+.1f}, {J(NH, '은', '는')} {hq[i]:+.1f}"))
    return out
def narr(t, outs):   # 12/19 총평 그림에서 가져온 근거 — 두 시즌 861경기 검증
    R = _regs_now(t); on = {_nm(x) for x in outs}; nm = lambda p: NK.get(p["name"], p["name"])
    tr = max(R, key=lambda p: p["reb"]) if R else None
    big = [nm(p) for p in R if _nm(p["name"]) in on and (p.get("pos") == "C" or (p is tr and p["reb"] >= 7))]
    out = [nm(p) for p in R if _nm(p["name"]) in on]
    top = max(R, key=lambda p: p["pts"]) if R else None
    G = [d for d in DOCS if t in d["teams"] and d.get("status") == "closed"][-15:]
    o3m = sum(d["ts"][d["away"] if d["home"] == t else d["home"]]["tpm"] for d in G); o3a = sum(d["ts"][d["away"] if d["home"] == t else d["home"]]["tpa"] for d in G)
    stc = None
    r = RW.get(t)
    if r and G:
        last = {_nm(x["n"]) for x in G[-1]["ps"].get(t, []) if x.get("starter")}
        stc = sum(1 for _, n, _ in r["starters"] if _nm(_full(t, n)) not in last)
    try: sc = scout(t, outs)
    except Exception as e: print("포지션 평가 실패", t, repr(e)); sc = None
    try: ls = lineup_struct(t, outs)
    except Exception as e: print("구조 계산 실패", t, repr(e)); ls = None
    try: gd = guard_view(t, on)
    except Exception as e: print("1·2번 유형 실패", t, repr(e)); gd = None
    return dict(big=big, out=out, top=[nm(top), round(top["pts"], 1)] if top else None, o3=round(o3m / o3a, 3) if o3a else None, stc=stc, ls=ls, sc=sc, df=team_def().get(t), gd=gd)
def sel_score(ah, pa):
    """골라 보기 점수 (12/19): 좋은 근거 수 − 피할 근거 수. 근거마다 두 시즌(861경기) 모두 같은 방향인 것만.
    점수 3 이상 78.4%(37) · 2 이상 67.2%(186) · 1 54.9% · 0 50.4% · −1 이하 41.9%(155). 같은 경기들로 찾은 근거라 실제 기록으로 확인 중."""
    if not ah or not pa: return None
    sd = ah["side"]; i = 0 if sd == "h" else 1; f = pa.get("f") or {}
    line = ah["line"]; dog = line > 0; a = abs(line)
    msd = "h" if pa.get("p_ah", 0.5) >= 0.5 else "a"; sup = pa.get("sup") or {}
    top = max(sup, key=sup.get) if sup and msd == sd else None
    stk = f.get("streak") or [0, 0]; miss = f.get("miss") or [0, 0]
    good, bad = [], []
    if ah.get("rec"): good.append(["추천", "60.7%"])
    if stk[1 - i] <= -2: good.append([f"상대 {-stk[1 - i]}연패 중", "59.7%"])
    if pa.get("vol") is not None and pa["vol"] < 24.69: good.append(["기복 적은 경기", "58.1%"])
    if not dog and 3.5 <= a < 5.5: good.append(["마핸 4~5점", "62.2%"])
    if top == "홈원정": good.append(["홈·원정 성적이 가장 큰 받침", "58.1%"])
    if not dog and a < 2.5: bad.append(["마핸 2점 이하", "31.8%"])
    if dog and 5.5 <= a < 7.5: bad.append(["플핸 6~7점", "45.7%"])
    if miss[i] >= 71.6: bad.append(["우리 쪽 결장 많음", "48.0%"])
    if top == "흐름": bad.append(["최근 흐름이 가장 큰 받침", "47.5%"])
    _nx = pa.get("nx") or {}; _me, _op = (_nx.get("h"), _nx.get("a")) if sd == "h" else (_nx.get("a"), _nx.get("h"))
    _ml, _ol = (_me or {}).get("ls"), (_op or {}).get("ls")
    if _ml and _ol and _ml["pg"][1] - _ol["pg"][1] >= 2.2:   # 12/21 추가: 고를 경기 154→196경기, 적중 71.4% 그대로
        good.append([f"1번 경기 조율 우위({_ml['pg'][0]} 어시스트 {_ml['pg'][1]} vs {_ol['pg'][0]} {_ol['pg'][1]})", "60.7%"])
    nx = pa.get("nx") or {}; me_, op_ = (nx.get("h"), nx.get("a")) if sd == "h" else (nx.get("a"), nx.get("h"))
    if me_ and me_.get("big"): bad.append([f"우리 쪽 센터·리바운드 1위 결장({', '.join(me_['big'])})", "46.5%"])   # 12/19 추가: 고를 경기 67.0→71.4% (두 시즌 모두 오름)
    plus, minus = [], []   # 등급엔 안 넣고 보여만 주는 근거 (넣으면 고를 경기 적중이 오히려 내려감)
    if me_ and me_.get("o3") is not None and me_["o3"] < 0.337: plus.append([f"3점 수비가 좋음(상대 3점 {me_['o3'] * 100:.1f}% 허용)", "61.6%"])
    if op_ and op_.get("top") and op_["top"][1] < 20.78: plus.append([f"상대에 20점대 득점원이 없음(최다 {op_['top'][0]} {op_['top'][1]}점)", "62.0%"])
    if op_ and me_ and len(op_.get("out") or []) >= 2 and not me_.get("out"): minus.append([f"상대 주전급 {len(op_['out'])}명 결장 — 라인에 이미 과하게 반영되는 경우가 많음", "46.9%"])
    _ml2, _ol2 = (me_ or {}).get("ls"), (op_ or {}).get("ls")
    if _ml2 and _ol2 and _ol2["bc"] - _ml2["bc"] >= 16.1: plus.append([f"상대 앞선({'·'.join(_ol2['bcn'])})이 이름값으로 크게 앞섬 — 시장이 이런 이름값을 과하게 반영하는 편", "59.3%"])
    if me_ and (me_.get("stc") or 0) >= 2: minus.append([f"우리 선발이 지난 경기와 {me_['stc']}명 다름", "47.5%"])
    _mt, _ot = (pa.get("ts") or {}).get(sd), (pa.get("ts") or {}).get("a" if sd == "h" else "h")   # 12/21 팀 성향 검증(두 시즌 1404경기): 3쿼터 강한 팀 vs 약한 팀 → 강한 쪽 핸디 39.3%(39.5·38.7)
    _mq = ((TSTY.get(pa.get("_tm", {}).get(sd)) or {}).get("m") or {}).get("q") if pa.get("_tm") else None
    _oq = ((TSTY.get(pa.get("_tm", {}).get("a" if sd == "h" else "h")) or {}).get("m") or {}).get("q") if pa.get("_tm") else None
    if _mq and _oq:
        if _mq[2] >= 2 and _oq[2] <= -1: minus.append([f"우리가 3쿼터에 강한 팀(평균 {_mq[2]:+.1f}), 상대는 약한 팀({_oq[2]:+.1f}) — 이긴 적은 많아도 핸디는 자주 못 넘음", "39.3%"])
        elif _oq[2] >= 2 and _mq[2] <= -1: plus.append([f"상대가 3쿼터에 강한 팀(평균 {_oq[2]:+.1f}), 우리는 약한 팀({_mq[2]:+.1f}) — 시장이 상대를 비싸게 침", "60.7%"])
    _mg, _og = (me_ or {}).get("gd") or {}, (op_ or {}).get("gd") or {}   # 12/21 1·2번 유형 검증(두 시즌, 우리 픽 기준) — 보여만 줌
    _mp, _ms, _os = _mg.get("pg"), _mg.get("sg"), _og.get("sg")
    _odf = (op_ or {}).get("df") or {}
    if _mp and (_mp.get("tov36") or 0) >= 3.19 and 0 < (_odf.get("ftov_rk") or 99) <= 10: plus.append([f"우리 1번({_mp['ko']}) 턴오버가 많은데 상대가 뺏는 수비 {_odf['ftov_rk']}위 — 시장이 이 상성을 과하게 반영하는 편", "61.9%"])
    if _ms and _os and (_os.get("pts36") or 0) - (_ms.get("pts36") or 0) >= 6: plus.append([f"상대 2번({_os['ko']})이 득점에서 크게 앞섬(36분당 {_os['pts36']} vs {_ms['pts36']}) — 득점원 이름값이 라인에 들어간 편", "56.4%"])
    if _mp and _ms and (_mp.get("pts") or 0) + (_ms.get("pts") or 0) >= 38.6: minus.append([f"우리 앞선 득점 합 {(_mp['pts'] + _ms['pts']):.1f}점(리그 상위) — 이름값이 이미 라인에 비싸게 들어간 편", "46.4%"])
    tier = "pick" if len(good) >= 2 and not bad else ("avoid" if bad else "mid")   # 12/19: 피할 근거는 하나만 있어도 깎임 → 고를 경기 = 좋은 2+ & 피할 0 (빅맨 결장 추가 후 154경기 71.4%), 피할 경기 = 피할 1+
    return dict(score=len(good) - len(bad), good=good, bad=bad, tier=tier, plus=plus, minus=minus)
def ou_sel(ou, pa):
    """언오버 골라 보기 (12/19): 두 시즌 861경기 — 고를(좋은 1+·피할 0) 255경기 62.0% · 보통 51.9% · 피할(피할 1+) 234경기 44.4%."""
    x = (pa or {}).get("ou")
    if not ou or not x: return None
    o = ou["side"] == "o"; good, bad = [], []
    if o and x["miss_a"] >= 80.36: good.append(["오버 + 원정팀 결장 많음", "60.3%"])
    if o and x["gap"] >= 3.36: good.append(["오버 + 예상 총점이 라인보다 3.4점 이상 높음", "61.3%"])
    if x["pace"] >= 103.24: good.append(["빠른 경기(두 팀 예상 속도 상위 20%)", "61.3%"])
    if not o and x["b2b"] >= 1: bad.append(["언더 + 백투백 팀 있음", "44.3%"])
    if not o and x["paint_h"] < 44.44: bad.append(["언더 + 홈팀 페인트존 득점 적음", "38.4%"])
    if not o and x["h3"] >= 0.629: bad.append(["언더 + 3점이 많이 나오는 맞대결", "47.5%"])
    plus, minus = [], []   # 12/21 팀 성향 검증(두 시즌, 우리 언오버 픽 기준) — 보여만 줌
    tm = (pa or {}).get("_tm") or {}; H, A = TSTY.get(tm.get("h")), TSTY.get(tm.get("a"))
    if H and A:
        rim = any((X["rk"]["rim"] <= 10 or X["rk"]["drive"] <= 10) and Y["rk"]["o_rim_fg"] <= 10 for X, Y in ((H, A), (A, H)))
        if rim: (plus if o else minus).append(["골밑·돌파 팀 vs 약한 골밑 수비 맞대결", "오버 57.5%" if o else "언더 47.5%"])
        if H["rk"]["tov100"] <= 10 and A["rk"]["tov100"] <= 10 and not o: minus.append(["두 팀 다 턴오버 많음 — 실점이 쉽게 나는 경기", "언더 45.8%"])
    return dict(good=good, bad=bad, tier="pick" if good and not bad else ("avoid" if bad else "mid"), plus=plus, minus=minus)
SEL_LIVE = ("우리 쪽 결장 많음", "우리 쪽 센터")   # 결장 소식으로만 바뀌는 근거 — 확정 뒤에도 최신으로
def sel_keep(sv, nv):
    """확정 픽의 골라 보기: 확정 때 잡힌 좋은 근거·결장 아닌 피할 근거는 그대로 두고(시간마다 흔들리지 않게), 결장 근거와 참고 줄만 최신으로."""
    if not nv: return sv
    if not sv: sv = nv
    g0 = sv.get("good0", sv.get("good", [])); b0 = sv.get("bad0", [b for b in sv.get("bad", []) if not b[0].startswith(SEL_LIVE)])
    bad = b0 + [b for b in nv["bad"] if b[0].startswith(SEL_LIVE)]
    tier = "pick" if len(g0) >= 2 and not bad else ("avoid" if bad else "mid")
    return dict(nv, good=g0, bad=bad, good0=g0, bad0=b0, score=len(g0) - len(bad), tier=tier)
def make_pick(m, lines, start, gid, pml=None, pa=None, ctx=None):
    """확정 전엔 매번 새로 계산. 확정 뒤엔 확정 픽을 그대로 두고, 경기 시작 전까지 다시 계산해
    라인 변동·결장/불투명 변동이 있을 때만 반대쪽이면 '바뀜'(새 픽, 추천 여부 포함)으로 표시. 근거 없는 흔들림은 무시."""
    if not m or D < PICK_START: return None
    new = _fresh_pick(m, lines, start, pml, pa)
    old = PREVPK.get(gid)
    if old and old.get("fixed"):
        if old.get("ou") and pa and "sel" not in old["ou"] and old["ou"].get("src") == "all": old["ou"]["sel"] = ou_sel(old["ou"], pa)   # 확정 때 한 번만
        if old.get("ah") and pa: old["ah"]["sel"] = sel_keep(old["ah"].get("sel"), sel_score(old["ah"], pa))   # 확정 때 근거는 그대로, 결장 근거만 최신으로
        try: t0 = dt.datetime.strptime(start, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
        except Exception: t0 = None
        if new and t0 and dt.datetime.now(dt.timezone.utc) < t0:
            sn = old.get("snap") or dict(hv=(old.get("ah") or {}).get("hv"), tv=(old.get("ou") or {}).get("tv"))   # 예전 확정 픽은 라인만 비교
            if (old.get("ou") or {}).get("src") == "final" and new.get("ou") and m.get("t") is not None and lines.get("tv") is not None:   # 예전 방식(시뮬 총점)으로 확정된 픽은 같은 방식으로 다시 봄 — 방식 차이로 생기는 가짜 바뀜 방지
                po = m.get("p_ou") or 0.5; sd_ = "o" if m["t"] > lines["tv"] else "u"
                new["ou"] = dict(new["ou"], side=sd_, p=round(po if sd_ == "o" else 1 - po, 3))
            nw = dict(at=now_kst().strftime("%m-%d %H:%M"))
            for k in ("ah", "ou"):
                if new.get(k) and old.get(k):
                    R = _reasons(sn, lines, ctx, k)
                    nw[k] = dict(side=new[k]["side"], p=new[k]["p"], line=new[k].get("line", new[k].get("tv")), rec=new[k].get("rec"), nsup=new[k].get("nsup"))
                    nw["chg_" + k] = bool(R) and new[k]["side"] != old[k]["side"]
                    nw["why_" + k] = R
            nw["risk"] = new.get("risk")
            old["now"] = nw
        return old
    if new: new["snap"] = _snap(lines, ctx)
    return new
def _fresh_pick(m, lines, start, pml=None, pa=None):
    pk = {}
    if m.get("p_ah") is not None and lines["hv"] is not None:
        p = m["p_ah"]; side = "h" if p > 0.5 else "a" if p < 0.5 else ("h" if m["gap_m"] > 0 else "a")
        side, flip, why = ah_rule(p, m["gap_m"])
        if pa: p = pa["p_ah"]; side = "h" if p >= 0.5 else "a"; flip = False; why = "all"   # 종합 픽 모델
        if pa and pa.get("comfy"): flip = side == "a"; side = "h"; why = "comfy"   # 편한 일정 홈팀 → 홈 (검증 92/156)
        pk["ah"] = dict(flip=flip, why=why, f=(pa or {}).get("why"), side=side, line=lines["hv"] if side == "h" else -lines["hv"], hv=lines["hv"], p=round(p if side == "h" else 1 - p, 3), mm=m["m"], gap=m["gap_m"])
    if m.get("p_ou0") is not None and lines["tv"] is not None:
        gt = round(m["t0"] - lines["tv"], 1)
        if pa:   # 12/19~ 종합 픽 모델 오버 확률 높은 쪽 (두 시즌 861경기 52.8% / 이번 시즌 시뮬 기준 225경기에서 시뮬 47.1% vs 종합 50.7%)
            p = pa["p_ou"]; side = "o" if p >= 0.5 else "u"
            pk["ou"] = dict(side=side, tv=lines["tv"], p=round(p if side == "o" else 1 - p, 3), mt=m["t0"], gap=gt, src="all")
            pk["ou"]["sel"] = ou_sel(pk["ou"], pa)
        elif True:   # (12/11 15시~12/19) 시뮬 최종 예상 총점 > 라인이면 오버 — 이번 시즌 225경기 47.1%, 차이 클수록 더 틀려서 중지
            tf = m["t"]; side = "o" if tf > lines["tv"] else "u"; p = m.get("p_ou") or 0.5
            pk["ou"] = dict(side=side, tv=lines["tv"], p=round(p if side == "o" else 1 - p, 3), mt=round(tf, 1), gap=round(tf - lines["tv"], 1), src="final")
        elif False and pml:   # (12/10 17시 사용 중지) 픽 모델(경기 결과로 직접 학습)의 오버 확률이 높은 쪽
            p = pml["p"]; side = "o" if p >= 0.5 else "u"
            pk["ou"] = dict(side=side, tv=lines["tv"], p=round(p if side == "o" else 1 - p, 3), mt=m["t0"], gap=gt, src="ml", top=bool(pml["top"]), rgap=pml["gap"], miss=pml["miss"])
        else:
            p = m["p_ou0"]; side = "o" if p > 0.5 else "u" if p < 0.5 else ("o" if gt > 0 else "u")   # 높은 쪽
            pk["ou"] = dict(side=side, tv=lines["tv"], p=round(p if side == "o" else 1 - p, 3), mt=m["t0"], gap=gt)
    if not pk: return None
    # 추천·주의·민감 (MSF 방식을 NBA 검증 결과로 맞춤)
    if pa and pk.get("ah"):
        pk["ah"]["rec"] = bool(pa.get("rec")); pk["ah"]["sup"] = pa.get("sup"); pk["ah"]["nsup"] = pa.get("nsup"); pk["ah"]["wp"] = pa.get("wp"); pk["ah"]["wc"] = pa.get("wc")
        dw = pa.get("doubt") or {}
        if dw.get("who"):
            alt_side = "h" if dw["p_ah"] >= 0.5 else "a"
            pk["risk"] = dict(lv="민감" if alt_side != pk["ah"]["side"] else "주의", who=dw["who"], alt=alt_side, alt_p=round(dw["p_ah"] if alt_side == "h" else 1 - dw["p_ah"], 3))
        else: pk["risk"] = dict(lv="무관", who=[])
        if pa.get("dog"):   # 역배: 추천 + 플핸 픽 + 핸디 3점 이하 → 언더독 일반승 (검증 29경기 17승, 수익률 +22%)
            ds = "h" if pa.get("dog_side") == "home" else "a"; ml = lines.get("ml")
            pk["dog"] = dict(side=ds, odd=(ml[0] if ds == "h" else ml[1]) if ml else None)
    if pk.get("ou"): pk["ou"]["warn"] = pk["ou"].get("src") == "final" and abs(pk["ou"].get("gap") or 0) >= 3   # 시뮬 총점이 라인과 3점 이상 차이: 이번 시즌 41/94(43.6%)
    try: t0 = dt.datetime.strptime(start, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
    except Exception: t0 = None
    if pk.get("ah") and pa: pk["ah"]["comfy"] = bool(pa.get("comfy")); pk["ah"]["tired"] = bool(pa.get("tired")); pk["ah"]["sel"] = sel_score(pk["ah"], pa)
    pk.update(rule="all2" if pa else "base2", src=lines.get("src"), fixed=bool(t0 and dt.datetime.now(dt.timezone.utc) >= t0 - dt.timedelta(hours=PICK_FIX_H)), at=now_kst().strftime("%m-%d %H:%M"))
    return pk
def why(lines):
    res = []
    for w in lines or []:
        m = re.match(r"(.+?) 결장\(출전시간 비중 (\d+)%.*?\) → (공격 [^·]+· 수비 [^ ]+)", w)
        if m and m.group(3).strip() not in ("공격 -0.0 · 수비 +0.0", "공격 +0.0 · 수비 -0.0"):
            res.append([NK.get(m.group(1), m.group(1)), int(m.group(2)), m.group(3).strip()])
    return sorted(res, key=lambda x: -x[1])[:4]
def story(g, pa, pk, lines, outs, lu):
    """픽 카드 설명: 직전 경기 → 득점 구조 → 결장·일정 → 상성 → 배당 → 반대 근거 → 결론"""
    if not pa or not pk or not pk.get("ah"): return None
    H, A = g["home"], g["away"]; nH, nA = KO.get(H, H), KO.get(A, A); N = {"h": nH, "a": nA}
    ah = pk["ah"]; sd = ah["side"]; me, op = (nH, nA) if sd == "h" else (nA, nH)
    out = []
    def last(n, x):
        if not x: return None
        r = "승" if x["pf"] > x["pa"] else "패"
        return f"{n} {x['d'][5:].replace('-', '/')} {'홈' if x['home'] else '원정'}에서 {KO.get(x['opp'], x['opp'])} 상대 {x['pf']}-{x['pa']} {r}({x['pf'] - x['pa']:+d})"
    L = [t for t in (last(nA, pa["last"][1]), last(nH, pa["last"][0])) if t]
    st = pa["f"]["streak"]; sk = lambda n, v: f"{n} {abs(v)}연{'승' if v > 0 else '패'}" if abs(v) >= 2 else None
    L += [t for t in (sk(nA, st[1]), sk(nH, st[0])) if t]
    if L: out.append(["직전 경기", " · ".join(L)])
    sh, sa = pa["sty"]
    pc = lambda v: f"{v * 100:.0f}%"
    t3 = f"{nA}는 득점의 {pc(sa['pts3'])}가 3점(성공률 {pc(sa['tp'])}), {nH}는 {pc(sh['pts3'])}(성공률 {pc(sh['tp'])})"
    d3 = f"상대 3점 허용률은 {nA} {pc(sa['o_tp'])} · {nH} {pc(sh['o_tp'])}"
    pt = f"페인트존 득점은 100번 공격당 {nA} {sa['paint']:.0f}점(허용 {sa['o_paint']:.0f}) · {nH} {sh['paint']:.0f}점(허용 {sh['o_paint']:.0f})"
    pe = (sh["paint"] + sa["o_paint"]) - (sa["paint"] + sh["o_paint"])
    pw = f" → 페인트존 싸움은 {nH if pe > 0 else nA} 쪽이 유리({abs(pe):.0f}점)" if abs(pe) >= 4 else " → 페인트존 싸움은 비슷"
    out.append(["득점 구조", f"{t3}. {d3}. {pt}{pw}."])
    o2 = []
    for k, n in (("a", nA), ("h", nH)):
        os_ = [NK.get(x, x) for x in outs["outs"]["home" if k == "h" else "away"]][:4]
        if os_: o2.append(f"{n} 결장: {', '.join(os_)}")
    db = [NK.get(x, x) for x in outs["doubt"]["home"] + outs["doubt"]["away"]]
    if db: o2.append(f"출전 불투명: {', '.join(db[:4])}")
    rs, bb = pa["f"]["rest"], pa["f"]["b2b"]
    ph = pa.get("prevhome") or [None, None]
    sc = lambda n, r, b, w: f"{n} {'백투백' if b else f'{r}일 휴식'}" + ("" if w is None else f"(직전 {'홈' if w else '원정'})")
    o2.append(f"{sc(nA, rs[1], bb[1], ph[1])} · {sc(nH, rs[0], bb[0], ph[0])}")
    if pa.get("comfy"): o2.append(f"{nH}는 홈 경기 뒤 쉬고 다시 홈이라 편한 일정 — 이런 홈팀은 지난 경기에서 핸디 59%")
    if pa.get("tired"): o2.append(f"{nA}는 원정에서 원정으로 이어지는 백투백")
    out.append(["결장·일정", " / ".join(o2)])
    sup = pa.get("sup") or {}
    lm = pa.get("lu_m"); hv = lines.get("hv")
    m2 = []
    if lm is not None and hv is not None:
        m2.append(f"오늘 나올 선수들로만 계산하면 {nH if lm > 0 else nA} {abs(lm):.1f}점 우세 예상(라인은 {nH if hv < 0 else nA} {abs(hv):g}점 우세)")
    m2.append(f"묶음별로 {me} 쪽을 받치는 건 " + (", ".join(k for k, v in sup.items() if v > 0) or "없음"))
    out.append(["상성", ". ".join(m2)])
    ml = lines.get("ml"); dk = (g.get("open"), g.get("mkt"))
    b2 = [f"핸디 {nH} {hv:+g}" if hv is not None else None, f"기준점 {lines['tv']:g}" if lines.get("tv") is not None else None,
          f"일반승 {nA} {ml[1]:.2f} · {nH} {ml[0]:.2f}" if ml else None]
    if dk[0] and dk[1] and dk[0][0] is not None and dk[1][0] is not None and dk[0][0] != dk[1][0]:
        b2.append(f"핸디가 처음 {nH} {dk[0][0]:+g}에서 {dk[1][0]:+g}로 움직임")
    out.append(["배당", " · ".join(t for t in b2 if t)])
    con = [k for k, v in sup.items() if v < 0]
    neg = [w for w, v in (pa.get("why") or []) if (v < 0) == (sd == "h")][:2]
    c2 = (f"{op} 쪽 근거: " + ", ".join(con)) if con else "반대쪽을 받치는 묶음은 없음"
    pass
    rk = pk.get("risk") or {}
    if rk.get("lv") == "민감": c2 += f". {', '.join(rk['who'])} 빠지면 픽이 {N[rk['alt']]} 쪽으로 바뀜"
    out.append(["반대 근거", c2])
    cl = f"{me} {'플핸' if ah['line'] > 0 else '마핸'} {ah['line']:+g} ({ah['p'] * 100:.0f}%)" + (" · 편한 일정 규칙" if ah.get("why") == "comfy" else "")
    tags = []
    if pk.get("dog"): tags.append(f"역배 {N[pk['dog']['side']]} 일반승" + (f" {pk['dog']['odd']:.2f}" if pk['dog'].get('odd') else ""))
    ou = pk.get("ou")
    if ou: cl += f" · {'오버' if ou['side'] == 'o' else '언더'} {ou['tv']:g} (예상 총점 {ou['mt']:.1f})"
    out.append(["결론", cl + (" · " + " · ".join(tags) if tags else "")])
    return out
# ---------- 총평: 분석가처럼 말로 풀어 쓴 경기별 글 ----------
def _bat(w):
    c = (w or " ")[-1]
    if "가" <= c <= "힣": return (ord(c) - 0xAC00) % 28 != 0
    return c in "013678"
def J(w, a, b): return f"{w}{a if _bat(w) else b}"   # J(이름, "은", "는")
def EY(w): return f"{w}{'이에요' if _bat(w) else '예요'}"
GPLAIN = {"라인업": "오늘 라인업", "상성": "공수 상성", "흐름": "최근 흐름", "일정": "일정", "홈원정": "홈·원정 성적", "기복": "경기력 기복"}
def _role(p):
    R = []
    if p["pts"] >= 17: R.append("주 득점원")
    if p["ast"] >= 5.5: R.append("공격 조립")
    if p["reb"] >= 8: R.append("리바운드·골밑")
    if p["tpa"] >= 6 and p["tp"] >= 36: R.append("외곽 슈터")
    if not R: R.append("주전 로테이션")
    return R
def _outline(n, p, opp, ORK, rest, first=True):
    """빠진 선수 한 명: 역할 → 무엇이 약해지는지 → 상대에게 어떤 이득인지"""
    R = _role(p); st = f"{p['n']}(평균 {p['pts']:.1f}점 {p['reb']:.1f}리바 {p['ast']:.1f}어시)"
    s = f"{J(n, '은', '는')} {st}{'이' if _bat(p['n']) else '가'} 빠져요. " if first else f"{st}도 없어요. "
    eff = []; gain = []
    if "주 득점원" in R:
        nx = max(rest, key=lambda q: q["pts"]) if rest else None
        eff.append(f"팀 득점을 책임지던 선수라 공격 생산량이 크게 줄고" + (f", 득점 부담이 {nx['n']}({nx['pts']:.1f}점)에게 몰려요" if nx else ""))
        if 0 < ORK.get("drtg", 99) <= 10: gain.append(f"{J(opp, '은', '는')} 수비 효율 리그 {ORK['drtg']}위라 득점원이 빠진 팀을 묶기 좋은 상대예요")
    if "공격 조립" in R:
        eff.append("공을 운반하고 찬스를 만들어 주던 선수가 없어서 공격 흐름이 끊기기 쉬워요")
        if 0 < ORK.get("ftov", 99) <= 10: gain.append(f"{J(opp, '은', '는')} 턴오버 유도가 리그 {ORK['ftov']}위라 실책을 노리기 좋아요")
    if "리바운드·골밑" in R:
        eff.append("골밑 높이와 리바운드가 약해져요")
        if 0 < ORK.get("orebp", 99) <= 10: gain.append(f"{J(opp, '은', '는')} 공격 리바운드 리그 {ORK['orebp']}위라 세컨드 찬스가 늘 수 있어요")
    if "외곽 슈터" in R:
        eff.append(f"3점(성공률 {p['tp']}%)으로 공간을 벌려 주던 선수라 수비가 안쪽을 좁혀 막기 쉬워져요")
    if R == ["주전 로테이션"]: eff.append("벤치가 얇아져서 주전들이 더 오래 뛰어야 해요")
    return s + ". ".join(eff + gain) + "."
MANUAL = (load(os.path.join(MODEL, "talk_manual.json"), {}) or {}).get(D, {})
def talk(TA, TH, pa, pk, lines, outs, doubt, dk):
    if not pa or not pk or not pk.get("ah"): return None
    nA, nH = TA["n"], TH["n"]; N = {"h": nH, "a": nA}; T = {"h": TH, "a": TA}; O = {"h": "a", "a": "h"}
    ah = pk["ah"]; sd = ah["side"]; me, op = N[sd], N[O[sd]]
    SE = {k: T[k].get("sea") or {} for k in "ha"}; L10 = {k: T[k].get("l10") or {} for k in "ha"}; RK = {k: T[k].get("rk") or {} for k in "ha"}
    P1, P2, P3, P4 = [f"{J(nA, '과', '와')} {nH}의 경기예요."], [], [], []
    # 1) 흐름 — 직전 경기와 최근 10경기
    st = {"h": pa["f"]["streak"][0], "a": pa["f"]["streak"][1]}
    for k, x in (("h", pa["last"][0]), ("a", pa["last"][1])):
        if not x: continue
        n = N[k]; mg = x["pf"] - x["pa"]; opn = KO.get(x["opp"], x["opp"])
        r = ("크게 이겼어요" if mg >= 15 else "이겼어요") if mg > 0 else ("크게 졌어요" if mg <= -15 else "졌어요")
        s = f"{J(n, '은', '는')} 직전 {opn}전에서 {x['pf']}-{x['pa']}로 {r}" if False else f"{J(n, '은', '는')} 직전 {opn}전에서 {x['pf']}-{x['pa']}, {abs(mg)}점 차로 {r}"
        v = st[k]
        if v >= 3: s = s[:-2] + f"고, {v}연승 중이에요"
        elif v <= -3: s = s[:-2] + f"고, {-v}연패 중이에요"
        s += "."
        se, l = SE[k], L10[k]
        if l.get("ppg") and se.get("ppg"):
            do, dd = l["ortg"] - se["ortg"], l["drtg"] - se["drtg"]
            if do <= -3: s += f" 최근 10경기는 평균 {l['ppg']:.0f}점에 그쳐 공격이 시즌 때보다 확 식었어요."
            elif do >= 3: s += f" 최근 10경기는 평균 {l['ppg']:.0f}점으로 공격이 시즌보다 살아났어요."
            if dd >= 3: s += f" 수비도 최근 10경기 평균 {l['oppg']:.0f}점을 내줄 만큼 헐거워졌어요."
            elif dd <= -3: s += f" 최근엔 평균 {l['oppg']:.0f}점만 내줄 정도로 수비가 단단해졌어요."
        P1.append(s)
    # 2) 결장·일정 — 누가 빠지면 뭐가 약해지고 상대에게 뭐가 유리한지 (트레이드·예상 선발 먼저)
    for k in ("a", "h"):
        mv = T[k].get("moves") or {}
        if mv.get("gone") or mv.get("new"):
            s = f"{N[k]}는 최근 로스터가 바뀌었어요."
            if mv.get("gone"): s += " " + ", ".join(f"{x['n']}(평균 {x['pts']:.1f}점)" for x in mv["gone"][:3]) + "가 팀을 떠났고"
            if mv.get("new"): s += (" " if not mv.get("gone") else ", ") + ", ".join(f"{x['n']}({x['frm']}에서 평균 {x['pts']:.1f}점)" for x in mv["new"][:3]) + "가 들어왔어요."
            else: s = s[:-1] + "요."
            P2.append(s.replace("떠났고요.", "떠났어요."))
        for x in (T[k].get("joined") or [])[:2]:
            P2.append(f"{x['n']}는 {x['frm']}에서 와서 {x['since']}부터 {N[k]} 유니폼으로 {x['gp']}경기를 뛰었고, 그 사이 팀은 {x['w']}승 {x['l']}패예요.")
        pj = T[k].get("proj")
        if pj and pj.get("st"):
            P2.append(f"{N[k]} {pj['status']} 선발은 " + ", ".join(f"{n}" for _, n in pj["st"]) + "예요" + (" (로토와이어 기준)." if pj["status"] == "예상" else "."))
    for k in ("a", "h"):
        t = T[k]; ply = t.get("ply") or []
        big = [p for p in ply if p.get("st") == "결장" and (p["min"] >= 24 or p["pts"] >= 15)]
        rest = [p for p in ply if not p.get("st") or p.get("st") == "출전 유력"]
        for i, p in enumerate(big[:2]): P2.append(_outline(N[k], p, N[O[k]], RK[O[k]], rest, i == 0))
        if len(big) > 2: P2.append(f"{J(N[k], '은', '는')} {', '.join(p['n'] for p in big[2:4])}까지 빠져 로테이션도 얇아요.")
    for k, key in (("h", "home"), ("a", "away")):
        for nm in doubt[key][:2]:
            pl = next((p for p in (T[k].get("ply") or []) if p["n"] == NK.get(nm, nm)), None)
            if pl: P2.append(f"{N[k]} {pl['n']}(평균 {pl['pts']:.1f}점)는 출전이 불투명해요. 빠지면 {'·'.join(_role(pl))} 쪽이 약해지니 경기 전 결장 발표를 보세요.")
    rs, bb = pa["f"]["rest"], pa["f"]["b2b"]
    if pa.get("tired"): P2.append(f"{J(nA, '은', '는')} 원정에서 원정으로 이동하는 백투백이라 다리가 무거울 수 있어요. 후반 들어 슛이 짧아지고 수비 전환이 느려지는 경기가 많아요.")
    elif bb[1]: P2.append(f"{J(nA, '은', '는')} 백투백 원정이라 체력 부담이 있어요.")
    if bb[0]: P2.append(f"{nH}도 홈 백투백이라 체력이 넉넉하진 않아요." if bb[1] else f"{J(nH, '은', '는')} 홈이지만 백투백이에요.")
    if pa.get("comfy"): P2.append(f"{J(nH, '은', '는')} 홈 경기를 치르고 {rs[0]}일 쉰 뒤 이동 없이 다시 홈이에요. 이런 일정의 홈팀은 핸디를 잘 챙겨 왔어요.")
    elif not bb[0] and not bb[1] and abs(rs[0] - rs[1]) >= 2:
        k = "h" if rs[0] > rs[1] else "a"; P2.append(f"휴식은 {J(N[k], '이', '가')} {abs(rs[0] - rs[1])}일 더 쉬어서 체력은 앞서요.")
    # 3) 상성·시장
    for k in ("h", "a"):
        o = O[k]; r, ro = RK[k], RK[o]
        if 0 < r.get("ortg", 99) <= 8 and ro.get("drtg", 0) >= 21:
            P3.append(f"{N[k]} 공격(공격 효율 리그 {r['ortg']}위)이 {N[o]} 수비(수비 효율 {ro['drtg']}위)를 상대로는 편한 경기예요.")
        if 0 < r.get("tpar", 99) <= 6:
            P3.append(f"{J(N[k], '은', '는')} 3점 시도가 리그 {r['tpar']}번째로 많은 팀이라 그날 3점 컨디션에 따라 경기가 크게 갈려요" + (f". 게다가 {J(N[o], '은', '는')} 상대 3점을 리그 {ro['o_tp']}번째로 적게 허용하는 팀이에요." if 0 < ro.get("o_tp", 99) <= 10 else "."))
        if r.get("tp", 0) >= 26: P3.append(f"{J(N[k], '은', '는')} 3점 성공률이 리그 {r['tp']}위로 외곽이 약해요.")
        if r.get("tovp", 0) >= 24 and 0 < ro.get("ftov", 99) <= 8: P3.append(f"{J(N[k], '은', '는')} 턴오버가 많은 편(리그 {r['tovp']}위)인데 {J(N[o], '이', '가')} 공 뺏는 데 강해서(리그 {ro['ftov']}위) 속공을 내줄 수 있어요.")
        if 0 < r.get("orebp", 99) <= 8 and ro.get("drebp", 0) >= 22: P3.append(f"리바운드는 {J(N[k], '이', '가')} 유리해요 — 공격 리바운드 리그 {r['orebp']}위인데 {N[o]} 수비 리바운드는 {ro['drebp']}위예요.")
    sh, sa = pa["sty"]; pe = (sh["paint"] + sa["o_paint"]) - (sa["paint"] + sh["o_paint"])
    if abs(pe) >= 4:
        k = "h" if pe > 0 else "a"; P3.append(f"골밑 싸움은 {J(N[k], '이', '가')} 유리해요. 페인트존 득점이 많은 팀인데 {J(N[O[k]], '이', '가')} 골밑을 많이 내주는 편이에요.")
    lm, hv = pa.get("lu_m"), lines.get("hv")
    if lm is not None and hv is not None:
        lk = "h" if lm > 0 else "a"; mk = "h" if hv < 0 else "a"
        if abs(lm) < 2: P3.append(f"빠진 선수들까지 생각하면 오늘 전력은 거의 비슷한데, 핸디는 {N[mk]} {abs(hv):g}점 우세로 나왔어요." + (f" {N[mk]}에게 많이 준 라인이에요." if abs(hv) >= 4 else ""))
        elif lk != mk: P3.append(f"빠진 선수들까지 생각하면 오늘 전력은 {J(N[lk], '이', '가')} 더 낫다고 보는데, 핸디는 {N[mk]} {abs(hv):g}점 우세로 나왔어요. {N[mk]}에게 너무 많이 준 라인이에요.")
        elif abs(abs(lm) - abs(hv)) >= 4: P3.append(f"전력 차이는 {N[lk]} 쪽이 맞지만, " + (f"핸디 {abs(hv):g}점은 생각보다 작게 나왔어요." if abs(lm) > abs(hv) else f"핸디 {abs(hv):g}점은 좀 크게 나왔어요."))
    if dk and dk[0] and dk[1] and dk[0][0] is not None and dk[1][0] is not None and abs(dk[1][0] - dk[0][0]) >= 1.5:
        mv = dk[1][0] - dk[0][0]; k = "h" if mv < 0 else "a"
        P3.append(f"핸디가 처음 {nH} {dk[0][0]:+g}에서 {dk[1][0]:+g}로 움직였어요. 시장 돈이 {N[k]} 쪽으로 몰린 거예요.")
    sup = ah.get("sup") or pa.get("sup") or {}
    pro = [GPLAIN.get(k, k) for k, v in sup.items() if v > 0]; con = [GPLAIN.get(k, k) for k, v in sup.items() if v < 0]
    if pro and con: P3.append(f"정리하면 {', '.join(pro)}{'은' if _bat(pro[-1]) else '는'} {me} 편, {', '.join(con)}{'은' if _bat(con[-1]) else '는'} {op} 편이에요.")
    # 4) 결론 — 확률 대신 말로
    lab = "플핸" if ah["line"] > 0 else "마핸"; ou = pk.get("ou"); p = ah["p"]
    s = f"그래서 {me} {lab}({ah['line']:+g})"
    if ou: s += f"에 {'오버' if ou['side'] == 'o' else '언더'}({ou['tv']:g})"
    s += "를 봐요."
    if ah.get("why") == "comfy": s += f" 핸디는 {nH}의 편한 일정을 믿고 가는 픽이에요."
    elif ah.get("rec") or p >= 0.6: s += " 근거가 한쪽으로 확실히 몰려 있어서 오늘 자신 있는 경기예요."
    elif p < 0.53: s += " 다만 양쪽 근거가 팽팽해서 가볍게 보는 게 맞아요."
    if pk.get("dog") and pk["dog"].get("odd"): s += f" {J(N[pk['dog']['side']], '이', '가')} 그냥 이기는 역배(일반승 {pk['dog']['odd']:.2f})까지도 나올 수 있다고 봐요."
    if ou:
        l = [L10[k].get("ppg") for k in "ha"]; pc = [RK[k].get("pace", 15) for k in "ha"]
        why = []
        if all(x <= 10 for x in pc): why.append("두 팀 다 빠른 팀이라 공격 횟수가 많아요")
        elif all(x >= 20 for x in pc): why.append("두 팀 다 느린 팀이라 공격 횟수가 적어요")
        if all(l):
            sm = sum(l)
            if ou["side"] == "o" and sm > ou["tv"]: why.append(f"두 팀 최근 10경기 득점을 합치면 평균 {sm:.0f}점으로 기준점보다 높아요")
            if ou["side"] == "u" and sm < ou["tv"]: why.append(f"두 팀 최근 10경기 득점을 합쳐도 평균 {sm:.0f}점으로 기준점에 못 미쳐요")
        for k in "ha":
            r = RK[k]
            if ou["side"] == "o":
                if 0 < r.get("pace", 99) <= 5 and not all(x <= 10 for x in pc): why.append(f"{J(N[k], '은', '는')} 리그에서 {r['pace']}번째로 빠른 팀이에요")
                if r.get("drtg", 0) >= 22: why.append(f"{N[k]} 수비가 리그 {r['drtg']}위로 약해요")
                if 0 < r.get("ppg", 99) <= 7: why.append(f"{J(N[k], '은', '는')} 득점 리그 {r['ppg']}위 팀이에요")
            else:
                if r.get("pace", 0) >= 25 and not all(x >= 20 for x in pc): why.append(f"{J(N[k], '은', '는')} 리그에서 손꼽히게 느린 팀이에요")
                if 0 < r.get("drtg", 99) <= 8: why.append(f"{N[k]} 수비가 리그 {r['drtg']}위로 단단해요")
                if r.get("tp", 0) >= 25: why.append(f"{N[k]} 3점 성공률이 {r['tp']}위라 외곽에서 점수가 잘 안 나와요")
        w_ = "오버" if ou["side"] == "o" else "언더"
        if len(why) == 1: s += f" {w_}는 {why[0]}."
        elif why: s += f" {w_}를 보는 이유는 이래요. " + " ".join(x + "." for x in why[:3])
        if ou.get("warn"): s += " 다만 언오버는 기준점과 생각이 많이 갈리는 경기라 조심하세요."
    rk = pk.get("risk") or {}
    if rk.get("lv") == "민감": s += f" {'·'.join(rk['who'])}{'이' if _bat(rk['who'][-1]) else '가'} 빠지면 {N[rk['alt']]} 쪽으로 판단이 바뀌니 결장 발표를 꼭 확인하세요."
    P4.append(s)
    return [" ".join(x) for x in (P1, P2, P3, P4) if x]
def brief(nba):
    G = [x for x in nba if (x["m"].get("pick") or {}).get("ah") and x.get("status") == "scheduled"]
    if not G: return None
    nm = lambda x, s: x["h"]["n"] if s == "h" else x["a"]["n"]
    lab = lambda x: f"{nm(x, x['m']['pick']['ah']['side'])} {'플핸' if x['m']['pick']['ah']['line'] > 0 else '마핸'}"
    rec = [x for x in G if x["m"]["pick"]["ah"].get("rec")]; dog = [x for x in G if (x["m"]["pick"].get("dog") or {}).get("odd")]
    sen = [x for x in G if (x["m"]["pick"].get("risk") or {}).get("lv") == "민감"]; cf = [x for x in G if x["m"]["pick"]["ah"].get("comfy")]
    thin = [x for x in G if x["m"]["pick"]["ah"]["p"] < 0.53 and not x["m"]["pick"]["ah"].get("rec")]
    S = [f"오늘 남은 경기는 {len(G)}경기예요."]
    S.append(("가장 자신 있는 건 " + EY(", ".join(lab(x) for x in rec)) + ".") if rec else "오늘은 근거가 한쪽으로 확실히 몰린 경기가 없어요.")
    if dog: S.append("역배는 " + ", ".join(f"{nm(x, x['m']['pick']['dog']['side'])} 일반승({x['m']['pick']['dog']['odd']:.2f})" for x in dog) + "까지 노려볼 만해요.")
    if cf: S.append("일정이 편한 홈팀은 " + EY(", ".join(x["h"]["n"] for x in cf)) + ".")
    if thin: S.append(", ".join(f"{x['a']['n']}-{x['h']['n']}" for x in thin) + " 경기는 근거가 팽팽해서 가볍게 보세요.")
    if sen: S.append(", ".join(f"{x['a']['n']}-{x['h']['n']}" for x in sen) + " 경기는 출전 불투명 선수에 따라 판단이 바뀌니 결장 발표를 확인하세요.")
    return " ".join(S)

nba = []

for g in SL["games"]:
    k = g["away"] + g["home"]; gid = k.lower(); md = g.get("model") or {}
    sg = SCHI.get(g["id"], {}); L = sg.get("lines") or {}
    o = ((ODDS.get("nba") or {}).get(gid) or {}).get("odds") or {}
    dk_ml = L.get("ml") or {}; dk_mlo = L.get("ml_open") or {}
    lines = {"src": o.get("bk") if o.get("ah") else "DraftKings"}
    if o.get("ah") and o.get("ou"):
        lines.update(ml=o.get("ml"), hv=o["ah"][0], ah=o["ah"][1:], tv=o["ou"][0], ou=o["ou"][1:])
    else:
        mlh, mla = am2dec(dk_ml.get("home")), am2dec(dk_ml.get("away"))
        lines.update(ml=[mlh, mla] if mlh and mla else None, hv=g["mkt"][0], ah=None, tv=g["mkt"][1], ou=None)
    m = None; per = {}; qb = None; DTG = 0.0
    if Z is not None and f"{k}|full_m" in Z.files:
        DTG = (1 - KT) * (lines["tv"] - float((Z[k + "|full_t"] + dT).mean())) if KT < 1 and lines["tv"] is not None else 0.0
        fm, ft = zm(k + "|full_m"), zm(k + "|full_t")
        m = dict(m=round(float(fm.mean()), 1), t=round(float(ft.mean()), 1), hw=round(float((fm > 0).mean()), 3),
                 pts=[round(float((ft.mean() + fm.mean()) / 2), 1), round(float((ft.mean() - fm.mean()) / 2), 1)] if CAL_ON else [round(md.get("home_pts", 0), 1), round(md.get("away_pts", 0), 1)])
        if lines["hv"] is not None:
            m.update(p_ah=round(cover(fm, lines["hv"]), 3), gap_m=round(float(fm.mean()) + lines["hv"], 1))
            m["p_ah_c"] = round(0.5 + (m["p_ah"] - 0.5) * SH, 3)
        if lines["tv"] is not None:
            m.update(p_ou=round(over(ft, lines["tv"]), 3), gap_t=round(float(ft.mean()) - lines["tv"], 1))
            m["p_ou_c"] = round(0.5 + (over(Z[k + "|full_t"] + dT, lines["tv"]) - 0.5) * SHT, 3)
            m["p_ou0"] = round(over(Z[k + "|full_t"] + dT, lines["tv"]), 3); m["t0"] = round(float((Z[k + "|full_t"] + dT).mean()), 1)   # 당기기 전 모델 확률·총점 (픽 기준)   # 수축 보정 확률은 당기기 전 모델 확률 기준 (예전과 동일)
        try: qb = quarter_blend(g, k, lines["hv"], lines["tv"])
        except Exception as e: print("quarter_blend 실패", k, repr(e)); qb = None
        for q in ("q1", "q2", "q3", "q4", "h1", "h2"):
            qm, qt = zm(f"{k}|{q}_m", q), zm(f"{k}|{q}_t", q)
            per[q] = dict(m=round(float(qm.mean()), 1), t=round(float(qt.mean()), 1), hw=round(float((qm > 0).mean()), 3), d=round(float((qm == 0).mean()), 3))
        if o.get("h1_ah"): per["h1"].update(ah=o["h1_ah"], p_ah=round(cover(zm(k + "|h1_m", "h1"), o["h1_ah"][0]), 3))
        if o.get("h1_ou"): per["h1"].update(ou=o["h1_ou"], p_ou=round(over(zm(k + "|h1_t", "h1"), o["h1_ou"][0]), 3))
        if o.get("h1_3w"): per["h1"]["w3"] = o["h1_3w"]
        if o.get("q3_ah"): per["q3"].update(ah=o["q3_ah"], p_ah=round(cover(zm(k + "|q3_m", "q3"), o["q3_ah"][0]), 3))
    ho, hn = am2dec(dk_mlo.get("home")), am2dec(dk_ml.get("home")); ao, an = am2dec(dk_mlo.get("away")), am2dec(dk_ml.get("away"))
    hist = [{"t": hh["t"], **(hh["nba"].get(gid) or {})} for hh in (ODDS.get("history") or []) if (hh.get("nba") or {}).get(gid)]
    fa, fh = g["factors"]["away"], g["factors"]["home"]
    unc = [NK.get(u["full"], u["full"]) for u in ([g["unc"]] if g.get("unc") else []) + (g.get("unc2") or [])][:5]
    OUTS = {s2: [x for x in dict.fromkeys([re.match(r"(.+?) 결장", w).group(1) for w in ((g.get('adj') or {}).get(g[s2], {}).get('why') or []) if re.match(r"(.+?) 결장", w)] + espn_outs(g[s2]) + rw_outs(g[s2]))
                 if rw_status(g[s2]).get(x, "결장") == "결장"] for s2 in ("home", "away")}   # RotoWire가 선발·불투명으로 보는 선수는 결장에서 뺌(더 최신)
    try: d_et = (dt.datetime.strptime(sg.get("start"), "%Y-%m-%dT%H:%MZ") - dt.timedelta(hours=5)).date().isoformat()
    except Exception: d_et = D
    LU = lineupform.game_view(g["home"], g["away"], d_et, OUTS["home"], OUTS["away"]) if m else None
    _stp = lambda t: [(_full(t, n), "") for _, n, _ in RW[t]["starters"]] if RW.get(t) else None   # 12/21 구조 특징용 오늘 선발 (없으면 모델이 직전 경기 선발 사용)
    PA = pickall.predict(g["home"], g["away"], d_et, lines["hv"], lines["tv"], OUTS["home"], OUTS["away"], _stp(g["home"]), _stp(g["away"])) if m else None
    DBT = {s2: list(dict.fromkeys([p for p in espn_doubt(g[s2]) + rw_doubt(g[s2]) if p not in OUTS[s2]])) for s2 in ("home", "away")}
    if PA:
        try: PA["nx"] = dict(h=narr(g["home"], OUTS["home"]), a=narr(g["away"], OUTS["away"]))
        except Exception as e: print("narr 실패", gid, repr(e))
        try:
            PA["mu"] = style_mu(g["home"], g["away"], KO.get(g["home"], g["home"]), KO.get(g["away"], g["away"]))
            PA["ts"] = {sd: {k: (TSTY.get(g[k2]) or {}).get(k) for k in ("off", "de", "q")} for sd, k2 in (("h", "home"), ("a", "away"))}
            PA["_tm"] = {"h": g["home"], "a": g["away"]}
        except Exception as e: print("팀 성향 실패", gid, repr(e))
    if PA:   # 출전 불투명(데이 투 데이) 주요 선수가 빠지면 픽이 바뀌는지
        if DBT["home"] or DBT["away"]:
            PA2 = pickall.predict(g["home"], g["away"], d_et, lines["hv"], lines["tv"], OUTS["home"] + DBT["home"], OUTS["away"] + DBT["away"], _stp(g["home"]), _stp(g["away"]))
            if PA2: PA["doubt"] = dict(who=[NK.get(x, x) for x in DBT["home"] + DBT["away"]], p_ah=PA2["p_ah"])
    PK = make_pick(m, lines, sg.get('start'), gid, None, PA, dict(outs=OUTS, doubt=DBT))
    try: STY = story(g, PA, PK, lines, dict(outs=OUTS, doubt=DBT), LU)
    except Exception as e: print("story 실패", gid, repr(e)); STY = None
    PML = pickml.predict_ou(g["home"], g["away"], d_et, lines["tv"], lines["hv"], OUTS["home"], OUTS["away"]) if m else None
    TA, TH = team(g["away"], fa), team(g["home"], fh)
    for _sd, _tm in (("away", TA), ("home", TH)):
        if _tm.get("vs"): _tm["vs"] = dict(_tm["vs"], today=venue_today(_tm["vs"], OUTS.get(_sd, []), DBT.get(_sd, [])))
    try: TLK = talk(TA, TH, PA, PK, lines, OUTS, DBT, (g.get("open"), g.get("mkt")))
    except Exception as e: print("talk 실패", gid, repr(e)); TLK = None
    if (MANUAL.get("games") or {}).get(gid): TLK = MANUAL["games"][gid]   # 직접 쓴 총평이 있으면 그걸 씀
    nba.append(dict(id=gid, eid=g.get("eid"), time=g["kst"], start=sg.get("start"), status="scheduled",
                    a=TA, h=TH, h2h=h2h(g["away"], g["home"]), h2hp=h2h_prev(g["away"], g["home"]),
                    m=dict(md=m, per=per, qb=qb, lines=lines, pick=PK, story=STY, talk=TLK, pml=PML, pa=PA, lu=LU, dk=dict(open=g.get("open"), now=g.get("mkt")),
                           mlm=dict(open=[ho, ao], now=[hn, an]) if ho and hn and ao and an else None, hist=hist,
                           pat={s: lineup_pattern(g[s2], [re.match(r"(.+?) 결장", w).group(1) for w in ((g.get('adj') or {}).get(g[s2], {}).get('why') or []) if re.match(r"(.+?) 결장", w)]) for s, s2 in (('a', 'away'), ('h', 'home'))},
                           outs={s: [re.match(r"(.+?) 결장", w).group(1) for w in ((g.get('adj') or {}).get(g[s2], {}).get('why') or []) if re.match(r"(.+?) 결장", w)] for s, s2 in (('a', 'away'), ('h', 'home'))},
                           calib=dict(kM=kM, dM=dM, dT=dT) if CAL_ON else None, tshrink=dict(k=KT, dtg=round(DTG, 2)) if KT < 1 else None,
                           inj=dict(a=why((g.get("adj") or {}).get(g["away"], {}).get("why")), h=why((g.get("adj") or {}).get(g["home"], {}).get("why"))), unc=unc)))

# ---------- 4) 이전 파일과 합치기 (끝난 경기 유지 + 점수) ----------
fn = os.path.join(DATA, f"{D}.json"); prev = load(fn, {}) or {}
PREV = {x["id"]: x for x in prev.get("nba", [])}
byid = {g["id"]: g for g in SCH}
sched_of = lambda x: byid.get("e" + str(x.get("eid") or ""))
# 경기가 시작된 뒤에는 경기 전 분석(모델·라인·전력)을 그대로 고정 — 픽이 경기 중에 바뀌지 않게
for i, x in enumerate(nba):
    s_ = sched_of(x); p_ = PREV.get(x["id"])
    if s_ and s_.get("status") in ("inprogress", "closed") and p_ and (p_.get("m") or {}).get("md"):
        nba[i] = p_
have = {x["id"] for x in nba}
for x in prev.get("nba", []):
    if x["id"] not in have: nba.append(x)
for x in nba:
    s_ = sched_of(x)
    if s_ and s_.get("status") == "closed":
        x["status"] = "final"; x["score"] = {"a": s_.get("as"), "h": s_.get("hs")}
    elif s_ and s_.get("status") == "inprogress":
        x["status"] = "live"
nba.sort(key=lambda x: (x["time"], x["id"]))
EYE = MANUAL.get("eye") or {}   # 총평 픽: 모델 픽을 보기 전에 항목별 그림으로 먼저 정한 분석가 픽 (비교·채점용)
for x in nba:
    if isinstance(x.get("m"), dict): x["m"]["eye"] = EYE.get(x["id"])
    if (MANUAL.get("watch") or {}).get(x["id"]): x["watch"] = MANUAL["watch"][x["id"]]   # 관전포인트 (픽과 상관없는 글)
d0 = dt.date.fromisoformat(D)
out = dict(date=D, label=f"{d0.month}월 {d0.day}일 ({WD[d0.weekday()]})", updated=now_kst().strftime("%Y-%m-%d %H:%M"),
           odds_at=ODDS.get("fetched_at"), nba=nba, brief=MANUAL.get("brief") or brief(nba), talk_by="analyst" if MANUAL else "auto",
           review=MANUAL.get("review"),   # 경기 뒤 복기 총평 (직접 쓴 글)
           note="NBA 전력·선수·부상: ESPN 공개 데이터 · 모델: NBA 베팅 보드 포세션 시뮬 5만 회 · 배당: API-Sports(없으면 DraftKings)")
save(fn, out, compact=True)
SQ = []
for d in DOCS:
    L = ((d.get("lines") or {}).get("close") or {})
    if L.get("spread") is None or L.get("total") is None: continue
    ks = sorted(d["periods"], key=int)
    SQ.append([d["date"], d["home"], d["away"], L["spread"], L["total"], [d["periods"][k].get(d["home"], 0) for k in ks], [d["periods"][k].get(d["away"], 0) for k in ks]])
save(os.path.join(DATA, "season_q.json"), SQ, compact=True)
print(f"build {D}: NBA {len(nba)} (model {sum(1 for x in nba if x['m'].get('md'))})")
