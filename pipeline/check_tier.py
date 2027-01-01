"""급·조합 확정 전 관문: python3 pipeline/check_tier.py YYYY-MM-DD [--facts | --odds]
--facts: 모든 총평 픽의 '걸리는 것'을 자료에서 자동으로 뽑아 보여준다 (급을 매기기 전에 본다).
--odds : 급을 준 핸디·언오버 픽의 지금 DraftKings 배당을 ESPN에서 받아 combo.odds 에 적는다. 급이 없는 픽도 eye.ah.odd·eye.ou.odd 에 적는다(총평픽 표).
기본   : talk_manual[D].combo 를 기준(style_guide 10장)과 대조한다. [오류]가 하나라도 있으면 올리지 않는다.
라인업 대기(wait): 출전이 안 정해진 선수만 빼면 좋은 픽. 정해 둔 가정(on: in 뛴다 / out 빠진다)대로 자료를 다시 보고 급을 매긴다.
픽 열쇠는 "경기id|ml", "경기id|ah", "경기id|ou"."""

import re, json, glob, os, sys, urllib.request
from datetime import datetime, timezone
from itertools import combinations
from math import prod

import betman

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = sys.argv[1]
MODE = sys.argv[2] if len(sys.argv) > 2 else ""
TP = f"{ROOT}/model/talk_manual.json"
ALL = json.load(open(TP))
M = ALL.get(D) or {}
EY = M.get("eye") or {}
TX = M.get("games") or {}
S = {g["id"]: g for g in json.load(open(f"{ROOT}/site/data/{D}.json"))["nba"]}
G = sorted(
    (d for d in (json.load(open(f)) for f in glob.glob(f"{ROOT}/model/backfill/docs/*.json")) if d.get("status") == "closed" and "2026-10-20" <= d["date"] < D),
    key=lambda d: d["date"],
)
NAME = {1: "승부급", 2: "주력급", 3: "추가주력급"}
LIMIT = {1: 2, 2: 4, 3: 5} if D < "2027-01-01" else {}  # 2027-01-01 사용자 지시: 모든 급의 하루 개수 제한을 푼다
ALLOW = {1: 0, 2: 1, 3: 2}
NEW = D >= "2026-12-28"
MINODD = 3.0  # 12/27 사용자 요청: 적중 기록으로 다시 짠 급 기준(지침 10-1-2)과 조합 최소 3배
JUDGE = D >= "2026-12-30"  # 12/30 사용자 요청: 급은 기록이 아니라 매치업 판단(judge)이 정한다(지침 10-1-3)
BM = D >= betman.SINCE  # 2027-01-01 사용자 승인: 배트맨 추정 배당, 두 박스는 매일, 조합 후보(지침 10-3)
HOLD = {"없음": 1, "줄인다": 2, "남는다": 3}  # 상대의 답: 없음 → 승부급까지, 막을 방법이 있음 → 주력급까지, 살아 있음 → 추가주력급까지
AM = "오전 추가 박스"  # 오전 갱신에서 바뀐 것만 담는 새 박스 (2027-01-02 사용자 지시)
TAG = {"ml": "[일반승]", "ah": "[핸디]", "ou": "[언오버]"}
WEAK = ("근거가 약한", "방향만", "방향까지만", "힘을 줄 경기는 아니", "힘을 줄 픽은 아니", "힘을 많이 줄 픽은 아니", "힘은 싣지 않", "힘을 싣지 않")


def rec(t):
    v = [d["score"][t] * 2 > sum(d["score"].values()) for d in G if t in d["teams"]]
    return sum(v) / len(v) if v else 0.5


def games(t):
    return [d for d in G if t in d["teams"]]


def mar(d, t):
    return d["score"][t] * 2 - sum(d["score"].values())


def unclear(g):
    return [
        x["n"]
        for s in "ha"
        for x in g[s]["inj"]
        if x.get("rot") and "불투명" in x["st"] and ((x["pts"] or 0) >= 8 or (x.get("min") or 0) >= 20) and x.get("flag") != "기사상 출전 유력"
    ]


def outs(g, s, sup=()):  # sup: 빠진다고 가정한 선수
    k = {v[0]: n for n, v in (g[s].get("roster") or {}).items()}
    return {k[x["n"]] for x in g[s]["inj"] if x.get("rot") and (x["st"] == "결장" or x["n"] in sup) and x["n"] in k and (x["pts"] or 0) >= 8}


def same(g, s, sup=()):
    t, o = g[s]["k"], outs(g, s, sup)
    return [d for d in games(t) if not any(p["n"] in o and p["played"] and p["min"] > 0 for p in d["ps"][t])]


def ceiling(key, tot):
    """12/28부터 받을 수 있는 최대 급 (지침 10-1-2). (급 번호 또는 None, 이유)"""
    i, k = key.split("|")
    e = EY[i]
    if JUDGE:
        h = ((((M.get("combo") or {}).get("tiers") or {}).get(key) or {}).get("judge") or {}).get("hold")
        cap = 3 if k == "ou" or (k == "ah" and e["ml"]["side"] != e["ah"]["side"]) else 1  # 일반승은 상대 플핸을 골랐어도 막지 않는다(지침 10-1-4)
        if h not in HOLD:
            return cap, "매치업 판단(judge)으로 정한다"
        return max(cap, HOLD[h]), f"상대의 답이 '{h}'" + (" (언오버, 승과 다른 팀을 고른 핸디는 추가주력급까지)" if cap == 3 else "")
    if k == "ou":
        return 3, "언오버는 추가주력급까지"
    if e["ml"]["side"] != e["ah"]["side"]:
        return 3, "승과 핸디를 다른 팀으로 고름 — 추가주력급까지"
    a = ((S[i]["m"].get("pick") or {}).get("ah")) or {}
    good = (a.get("sel") or {}).get("good") or []
    if a.get("side") == e[k]["side"] and good and tot == 0:
        return 1, f"승·핸디 같은 팀, 피할 근거 없음, 좋은 근거({good[0][0]}), 걸리는 것 0개"
    return 2, "승·핸디 같은 팀, 피할 근거 없음"


def avoid(key):
    """사이트 핸디 픽이 내 쪽과 같은데 붙은 피할 근거 (급을 못 받는 이유)"""
    i, k = key.split("|")
    a = ((S[i]["m"].get("pick") or {}).get("ah")) or {}
    return [x[0] for x in (a.get("sel") or {}).get("bad") or []] if k != "ou" and a.get("side") == EY[i][k]["side"] else []


def facts(key, wait=None):
    no, fl, info = facts0(key, wait)
    if JUDGE:
        fl += [f"기록 참고(급을 막지 않음): {x}" for x in avoid(key)]
    elif NEW:
        no += [f"사이트 피할 근거: {x}" for x in avoid(key)]
    return no, fl, info


def facts0(key, wait=None):
    """(절대 탈락 이유, 걸린 것 목록, 참고 사실). wait 를 주면 라인업 때문에 막힌 것은 빼고, 적어 둔 가정대로 본다."""
    i, k = key.split("|")
    g, e = S[i], EY[i]
    p = e[k]
    no, fl, info = [], [], []
    sup = [w["n"] for w in wait or [] if w.get("on") == "out"]
    if wait is None:
        cb = M.get("combo") or {}
        fr = ((cb.get("tiers") or {}).get(key) or (cb.get("cand") or {}).get(key) or {}).get("free") or {}
        U = [n for n in unclear(g) if n not in (fr.get("who") or [])]  # free: 뛰든 쉬든 픽이 같은 선수(지침 10-1)
        no += [f"{n} 출전 불투명" for n in U]
        if not e.get("fixed") and (U or not fr.get("who")):
            no.append("확정 전 픽")
    para = next((q for q in TX.get(i, []) if q.startswith(TAG[k])), "")
    w = [z for z in WEAK if z in para]
    if w:
        no.append(f"총평에 '{w[0]}'이라고 쓴 픽은 참고용")
    if k == "ou":
        tv, side = p["tv"], p["side"]
        hit = lambda d: (sum(d["score"].values()) > tv) == (side == "o")
        V = {d["eid"] if "eid" in d else d["id"]: d for s in "ha" for d in same(g, s, sup)[-6:]}
        HH = [d for d in games(g["h"]["k"]) if g["a"]["k"] in d["teams"]]
        for d in HH:
            V[d.get("eid") or d["id"]] = d
        n, h = len(V), sum(hit(d) for d in V.values())
        info.append(f"지금 멤버·맞대결 {n}경기 중 {h}번 같은 쪽")
        if n < 4:
            fl.append("지금 멤버로 치른 경기가 적어 확인이 안 됨")
        elif h / n < 0.6:
            fl.append(f"지금 멤버 경기가 뒷받침하지 않음({h}/{n})")
        if HH and sum(hit(d) for d in HH) * 2 < len(HH):
            fl.append(f"맞대결 합계는 반대쪽({[sum(d['score'].values()) for d in HH]})")
        return no, fl, info
    s = p["side"]
    me, op = g[s]["k"], g["a" if s == "h" else "h"]["k"]
    HH = [mar(d, me) for d in games(me) if op in d["teams"]]
    hv = (p["hv"] if s == "h" else -p["hv"]) if k == "ah" else 0
    info.append(f"맞대결 {HH or '없음'} · 승률 {rec(me):.3f} 대 {rec(op):.3f}")
    if k == "ml" or hv < 0:  # 이겨야(벌려야) 하는 쪽
        info.append(fourth(op))
        info.append(fourth(me))
        if HH and all(abs(m) <= 6 for m in HH):
            (fl if NEW else no).append(f"맞대결이 모두 6점 이내({HH})")
        elif any(m <= 6 for m in HH):
            fl.append(f"맞대결에서 졌거나 6점 이내로 이김({HH})")
        if rec(me) < 0.6:
            fl.append(f"내 팀 승률이 6할 아래({rec(me):.3f})")
        if rec(op) > 0.4:
            fl.append(f"상대 승률이 4할 위({rec(op):.3f})")
        a = e["ah"]
        opp = "a" if s == "h" else "h"
        if not JUDGE and k == "ml" and a["side"] == opp and ((a["hv"] if opp == "h" else -a["hv"]) > 0):
            fl.append("같은 경기에서 상대 플핸을 골랐음")
        if k == "ah":
            v = [mar(d, me) + hv > 0 for d in same(g, s, sup)[-6:]]
            if len(v) < 3 or sum(v) * 2 < len(v):
                fl.append(f"지금 멤버로 이만큼 벌린 경기가 적음({sum(v)}/{len(v)})")
    else:
        v = [mar(d, me) + hv > 0 for d in same(g, s, sup)[-6:]]
        info.append(f"지금 멤버 최근 {len(v)}경기 중 {sum(v)}번 이 점수 안에서 버팀")
        if len(v) < 3 or sum(v) / len(v) < 0.6:
            fl.append(f"지금 멤버로 버틴 경기가 적음({sum(v)}/{len(v)})")
        if HH and any(m + hv < 0 for m in HH):
            fl.append(f"맞대결에서 이 점수를 못 버팀({HH})")
    return no, fl, info


def fourth(t):
    """4쿼터 힘: 3쿼터까지 뒤진 경기 역전승, 앞선 경기 역전패, 4쿼터 평균 득실"""
    b, l, q = [0, 0], [0, 0], []
    for d in games(t):
        o = [x for x in d["teams"] if x != t][0]
        P = d["periods"]
        m3 = sum(P[k][t] - P[k][o] for k in ("1", "2", "3") if k in P)
        win = mar(d, t) > 0
        if "4" in P:
            q.append(P["4"][t] - P["4"][o])
        if m3 < 0:
            b[0] += 1
            b[1] += win
        if m3 > 0:
            l[0] += 1
            l[1] += not win
    return f"{t} 뒤진 채 4쿼터 {b[0]}번 중 {b[1]}번 역전, 앞선 채 {l[0]}번 중 {l[1]}번 놓침, 4쿼터 평균 {sum(q) / max(1, len(q)):+.1f}"


def label(key):
    i, k = key.split("|")
    g, e = S[i], EY[i]
    p = e[k]
    s = p["side"]
    return f"{g['h']['n']}-{g['a']['n']} " + (
        f"{g[s]['n']} 승 {p['odd']}"
        if k == "ml"
        else f"{g[s]['n']} {p['hv'] if s == 'h' else -p['hv']:+g}" if k == "ah" else f"{'오버' if s == 'o' else '언더'} {p['tv']:g}"
    )


def top(no, fl, key=None):
    if NEW and key and not no:
        return NAME[ceiling(key, len(fl))[0]]
    return "참고용" if no else next((NAME[t] for t in (1, 2, 3) if len(fl) <= ALLOW[t]), "참고용")


def started(i):
    return bool(S[i].get("start")) and datetime.fromisoformat(S[i]["start"].replace("Z", "+00:00")) <= datetime.now(timezone.utc)


def fill_bm(C):
    """모든 총평 픽의 배트맨 추정 배당을 combo.bm 에 적는다. 조합을 확정했거나 시작한 경기는 적어 둔 값을 그대로 둔다."""
    B = C.setdefault("bm", {})
    dec = lambda a: None if a is None else 1 + (a / 100 if a > 0 else 100 / -a)
    for i, e in EY.items():
        if i not in S:
            continue
        need = [k for k in ("ml", "ah", "ou") if e.get(k) and not (B.get(f"{i}|{k}") and ((C.get("fixed") and not C.get("bought")) or started(i)))]
        if not need:
            continue
        pc = {}
        try:
            u = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={S[i]['eid']}"
            pc = (json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)).get("pickcenter") or [{}])[0]
        except Exception as x:
            print("배당 못 받음", i, repr(x)[:80])
        h, a = pc.get("homeTeamOdds") or {}, pc.get("awayTeamOdds") or {}
        for k in need:
            if k == "ml":
                v = betman.ml(S[i])
            elif k == "ah":
                v = betman.est(dec(h.get("spreadOdds")), dec(a.get("spreadOdds")))
            else:
                v = betman.est(dec(pc.get("overOdds")), dec(pc.get("underOdds")))
            if not v and k != "ml":
                v = [1.78, 1.78]  # 배트맨 핸디·언오버는 보통 1.72~1.84
            if v:
                B[f"{i}|{k}"] = v[0 if e[k]["side"] in ("h", "o") else 1]
    print("배트맨 추정", B)


def eye_odds(EY, S):
    """총평픽 표에 쓸 핸디·언오버 배당을 픽 옆에 적는다. 라인이 픽과 같을 때 값을 쓰고, 이미 움직였는데 적어 둔 값이 없으면 지금 배당에 mv(움직임) 표시를 한다. 시작한 경기는 건드리지 않는다."""
    dec = lambda a: None if a is None else round(1 + (a / 100 if a > 0 else 100 / -a), 2)
    for i, e in EY.items():
        if i not in S or started(i):
            continue
        try:
            pc = (
                json.load(
                    urllib.request.urlopen(
                        urllib.request.Request(
                            f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={S[i]['eid']}", headers={"User-Agent": "Mozilla/5.0"}
                        ),
                        timeout=20,
                    )
                ).get("pickcenter")
                or [{}]
            )[0]
        except Exception as x:
            print("배당 못 받음", i, repr(x)[:80])
            continue
        for k in ("ah", "ou"):
            q = e.get(k)
            if not q:
                continue
            v = (
                dec(pc.get("overOdds" if q["side"] == "o" else "underOdds"))
                if k == "ou"
                else dec((pc.get("homeTeamOdds" if q["side"] == "h" else "awayTeamOdds") or {}).get("spreadOdds"))
            )
            same = (pc.get("overUnder") == q["tv"]) if k == "ou" else (pc.get("spread") == q["hv"])
            if not v or (not same and q.get("odd") and not q.get("mv")):
                continue
            q["odd"] = v
            q.pop("mv", None)
            q["ln"] = q["tv"] if k == "ou" else q["hv"]  # ln: 이 배당을 받을 때의 픽 라인 (라인을 고치면 옛 배당을 안 쓴다)
            if not same:
                q["mv"] = 1


def same_pick(key, b):
    """얼린 폴(key!)이 지금 총평 픽·급과 같은가. 숫자만 1점 안쪽으로 움직인 것은 같은 픽으로 본다"""
    i, k = key.rstrip("!").split("|")
    p, t = (EY.get(i) or {}).get(k) or {}, ((C.get("tiers") or {}).get(f"{i}|{k}") or {})
    v = None if k == "ml" else p.get("tv") if k == "ou" else (p.get("hv") or 0) * (1 if p.get("side") == "h" else -1)
    if k == "ml" and p.get("side") == b["s"] and f"{i}|{k}" in (C.get("low") or {}):
        return True  # 배당만 낮아져 저배당이 된 승은 바뀐 픽이 아니다
    return p.get("side") == b["s"] and (k == "ml" or abs((v or 0) - b["v"]) <= 1) and (not b.get("t") or t.get("t") == b["t"]) and not t.get("wait")


def freeze():
    """오전 갱신 전에 낸 조합을 그대로 얼린다. 이번 작업에서 고친 것이 섞이지 않게 올라가 있는 판(origin/main)에서 읽는다"""
    import subprocess

    subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT)
    o = json.loads(subprocess.run(["git", "show", "origin/main:model/talk_manual.json"], cwd=ROOT, capture_output=True, text=True, check=True).stdout).get(D) or {}
    c, ey = o.get("combo") or {}, o.get("eye") or {}
    B = c.get("bought") or {}

    def one(k):
        if k.endswith("!"):
            return k
        i, m = k.split("|")
        q = ey[i][m]
        v = {"s": q["side"], **({} if m == "ml" else {"v": q["tv"] if m == "ou" else q["hv"] if q["side"] == "h" else -q["hv"]}), "t": ((c.get("tiers") or {}).get(k) or {}).get("t"), "od": (c.get("bm") or {}).get(k)}
        n = k + "!"
        while n in B and B[n] != v:  # 박스마다 건 숫자가 다르면 따로 둔다 (!, !!, …)
            n += "!"
        B[n] = v
        return n

    L = [b for b in c.get("boxes") or [] if not (b.get("n") or "").startswith(AM)]
    for b in L:
        b["main"] = [one(k) for k in b["main"]]
        if b.get("sub"):
            b["sub"] = one(b["sub"])
        b.setdefault("bought", "밤 조합")
    if c.get("small"):
        c["small"]["legs"] = [one(k) for k in c["small"]["legs"]]
        c["small"].setdefault("bought", "밤 조합")
    n = M.setdefault("combo", {})
    n["boxes"] = L + [b for b in n.get("boxes") or [] if (b.get("n") or "").startswith(AM)]
    n["bought"] = B
    n.setdefault("night", {k: [ey[k.split("|")[0]][k.split("|")[1]]["side"], x["t"]] for k, x in (c.get("tiers") or {}).items() if not x.get("wait")})
    if c.get("small"):
        n["small"] = c["small"]
    json.dump(ALL, open(TP, "w"), ensure_ascii=False, indent=1)
    print("얼린 박스:", [b["n"] for b in L], "+ 네폴" if c.get("small") else "")


def combos(C, T, bad, ask):
    """2027-01-02부터의 조합 점검 (지침 10-3 맨 위). 배당은 모두 배트맨 추정(combo.bm)"""
    B, CD, LW, BX = C.get("bm") or {}, C.get("cand") or {}, C.get("low") or {}, [b for b in C.get("boxes") or [] if not b.get("bought")]
    HAVE = [b for b in C.get("boxes") or [] if b.get("bought")]  # 사용자가 이미 배팅한 박스: 건 때 그대로 두고 점검하지 않는다
    for b in HAVE:
        bad.extend(f"{b.get('n')}: 배팅한 박스인데 {k} 가 combo.bought 에 없음" for k in (b.get("main") or []) + [b.get("sub")] if k and k not in (C.get("bought") or {}))
    REC = r"\d+번 중 \d+번|\d+승 ?\d+패|승률|적중"
    few = len(C.get("few") or "") >= 30
    open_ = [i for i in EY if i in S and not started(i)]
    for i in open_:
        for k in ("ml", "ah", "ou"):
            if EY[i].get(k) and not B.get(f"{i}|{k}"):
                bad.append(f"{i}|{k}: 배트맨 추정 배당이 없음 (--odds 를 돌린다)")
    for key, w in LW.items():
        if not key.endswith("|ml") or (B.get(key) or 9) >= betman.LOW or len(str(w)) < 20:
            bad.append(f"low {key}: 1.2배 아래 일반승과 그 이유 한두 문장만 적는다")
    good = [k for k in {**T, **CD} if k.endswith("|ml") and (B.get(k) or 0) >= betman.MID and not (T.get(k) or {}).get("wait")]
    for key, x in CD.items():
        i, k = key.split("|")
        if i not in S or not (EY.get(i) or {}).get(k):
            bad.append(f"조합 후보 {key}: 없는 픽")
            continue
        lb = f"조합 후보 {key} {label(key)}"
        if key in T:
            bad.append(f"{lb}: 이미 급이 있음 — cand 에서 뺀다")
        for z in facts(key)[0]:
            if not (x.get("last") and "참고용" in z):  # last: 서브에만 넣는 차선 픽은 약하다고 쓴 픽도 된다
                bad.append(f"{lb}: 쓸 수 없음 — {z}")
        if x.get("last"):
            if len(x.get("risk") or "") < 15:
                bad.append(f"{lb}: 차선 픽인데 무엇이 약한지(risk)를 안 적음")
            if any(key in (b.get("main") or []) for b in BX) or key in ((C.get("small") or {}).get("legs") or []):
                bad.append(f"{lb}: 차선 픽은 메인 박스의 서브 자리에만 넣는다")
        if k == "ml" and (B.get(key) or 9) < betman.LOW:
            bad.append(f"{lb}: 1.2배 아래 승은 후보도 아님")
        if len(x.get("why") or "") < 40 or re.search(REC, x.get("why") or ""):
            bad.append(f"{lb}: 왜 이 픽인지(why)를 매치업과 흐름으로 40자 넘게 적는다. 전적은 쓰지 않는다")
    kst = datetime.now(timezone.utc).timestamp() + 9 * 3600
    if datetime.fromtimestamp(kst, timezone.utc).strftime("%Y-%m-%d %H") >= f"{D} 05":  # 경기 날 오전: 밤에 낸 조합은 그대로 두고 바뀐 것은 새 박스로
        if any(not (b.get("n") or "").startswith(AM) for b in BX) or (C.get("small") and not C["small"].get("bought")):
            bad.append("밤에 낸 조합을 얼리지 않음 — `python3 pipeline/check_tier.py D --freeze` 를 먼저 돌린다. 기존 박스는 급이 바뀌어도 고치지 않는다(지침 10-3)")
        moved = [k for b in HAVE for k in (b.get("main") or []) + ([b["sub"]] if b.get("sub") else []) if k in (C.get("bought") or {}) and not started(k.split("|")[0]) and not same_pick(k, C["bought"][k])]
        inn = {k.rstrip("!") for b in HAVE for k in (b.get("main") or []) + [b.get("sub") or ""]}
        new = [k for k in T if not T[k].get("wait") and not started(k.split("|")[0]) and "night" in C and k not in inn and (C["night"].get(k) or [None, 9])[0] != EY[k.split("|")[0]][k.split("|")[1]]["side"]]
        if (moved or new) and not BX and len(C.get("am") or "") < 30:
            bad.append(f"오전에 바뀐 픽({', '.join(dict.fromkeys(moved + new))})이 있는데 '{AM}'가 없음 — 바뀐 급으로 새 박스를 만든다. 정말 못 만들면 combo.am 에 까닭을 적는다")
    held = {k.rstrip("!") for b in HAVE for k in (b.get("main") or []) + [b.get("sub") or ""]}
    used = {}

    def legs(nm, L):
        if len({k.split("|")[0] for k in L}) != len(L):
            bad.append(f"{nm}: 같은 경기 픽이 두 개")
        mid = [k for k in L if k.endswith("|ml") and betman.LOW <= (B.get(k) or 0) < betman.MID]
        if len(mid) > 1:
            bad.append(f"{nm}: 1.2배대 승이 {len(mid)}개 — 하나까지")
        spare = [k for k in good if k not in held and not any(k in (z.get("main") or []) + [z.get("sub")] for z in BX)]
        for k in L:
            if k not in T and k not in CD:
                bad.append(f"{nm}: {k} 는 급도 조합 후보도 아님")
            if (T.get(k) or {}).get("wait"):
                bad.append(f"{nm}: {k} 는 라인업 대기 — 조합에 넣지 않는다")
            if k.endswith("|ml") and (B.get(k) or 9) < betman.LOW:
                bad.append(f"{nm}: {k} 배트맨 {B[k]}배 — 1.2배 아래 승은 조합에 넣지 않는다")
            if k in mid and (T.get(k) or {}).get("t") not in (1, 2) and spare:
                bad.append(f"{nm}: {k} 는 1.2배대인데 주력급이 아니고, 아직 안 쓴 1.3배 넘는 승({', '.join(spare)})이 있음 — 그걸 먼저 쓴다")

    def least(nm, L, lo):
        if not all(B.get(k) for k in L):
            return
        m = prod(B[k] for k in L)
        if m < lo - 0.005:
            (ask if C.get("fixed") and any(started(k.split("|")[0]) for k in L) else bad).append(
                f"{nm}: 배트맨 {len(L)}폴 {m:.2f}배 — {lo:g}배 이상이어야 함. 배당을 맞추려고 약한 픽을 넣지 말고 짝을 바꾼다")

    for b in BX:
        nm, mn, kd = b.get("n") or "이름 없는 박스", b.get("main") or [], b.get("k") or "main"
        L = mn + ([b["sub"]] if b.get("sub") else [])
        if kd not in ("main", "three", "fight") or len(mn) != (3 if kd == "three" else 2) or (b.get("sub") and kd != "main") or b.get("x"):
            bad.append(f"{nm}: k 는 main(2폴+서브)·three(세폴 메인)·fight(승부 조합 2폴) 중 하나. 서브는 main 에만, x 는 쓰지 않는다")
        if kd == "main" and not b.get("sub"):
            (ask if few and len(EY) < 3 else bad).append(f"{nm}: 서브를 비워 두지 않는다 — 좋은 픽이 모자라면 그나마 나은 참고픽을 차선(cand 의 last)으로 넣는다. 메인은 늘 세 폴(2폴+서브 또는 세폴 메인)이다. 두 폴만 낼 픽이면 승부 조합(fight)으로 만들고 메인 두 박스에 하나씩 나눠 넣는다")
        legs(nm, L)
        least(nm, mn, {"three": 3.0, "fight": 1.8}.get(kd, 2.1))
        if b.get("sub"):
            least(nm + " 서브까지", L, 3.2)
        if len(b.get("why") or "") < 20:
            bad.append(f"{nm}: 이 조합을 고른 이유가 없음")
        for k in L if kd != "fight" else ():
            used.setdefault(k, []).append(nm)
        out = [k for k in L if k in CD]
        rest = [k for k in T if not T[k].get("wait") and (B.get(k) or 0) >= (betman.LOW if k.endswith("|ml") else 1) and not any(k in (z.get("main") or []) + [z.get("sub")] for z in BX) and k.split("|")[0] not in {q.split("|")[0] for q in L if q not in out}]
        if out and rest:
            ask.append(f"{nm}: 조합 후보 {', '.join(out)} 를 썼는데 안 쓴 급 픽 {', '.join(rest)} 가 있음 — 급이 먼저다. 못 쓴 까닭이 why 에 있는가")
    for k, v in used.items():
        if len(v) > 1:
            bad.append(f"{k}: {' / '.join(v)} 메인 두 박스에 같은 픽 — 하나가 틀리면 같이 죽는다")
    FT, MB = [b for b in BX if b.get("k") == "fight"], [b for b in BX if b.get("k") != "fight"]
    if len(FT) > 1 or len(MB) > 2:
        bad.append("메인은 2박스, 승부 조합은 많아야 1개")
    for b in FT:  # 승부 조합의 두 픽은 메인 두 박스에 하나씩 (보험)
        at = [[n for n, z in enumerate(MB) if k in (z.get("main") or [])] for k in b.get("main") or []]
        if len(at) == 2 and not (at[0] and at[1] and at[0] != at[1]):
            (ask if few else bad).append(f"{b.get('n')}: 두 픽을 메인 두 박스의 메인 자리에 하나씩 나눠 넣지 않음")
    if len(MB) + len(HAVE) < 2 and len(EY) >= 2:
        (ask if few else bad).append("메인 박스가 2개가 안 됨 — 급이 모자라면 조합 후보(cand)로 채운다. 출전 불투명으로 정말 못 만들 때만 few 에 이유를 적는다")
    if C.get("small") and not C["small"].get("bought"):
        L = C["small"].get("legs") or []
        legs("소액 4폴", L)
        least("소액 4폴", L, 5.0)
        if len(L) != 4:
            bad.append("소액 조합은 4폴")


if __name__ == "__main__":
    if MODE == "--freeze":
        freeze()
        sys.exit()
    if MODE == "--facts":
        for i in S:
            for k in ("ml", "ah", "ou"):
                if (EY.get(i) or {}).get(k):
                    no, fl, info = facts(f"{i}|{k}")
                    print(
                        f"{i}|{k} {label(f'{i}|{k}')} → 최대 {top(no, fl, chr(124).join((i, k)))}\n    "
                        + " / ".join(["탈락: " + x for x in no] + ["걸림: " + x for x in fl] + info)
                    )
                    U = unclear(S[i])
                    for on, nm in (("in", "뛰면"), ("out", "빠지면")) if U else ():
                        n2, f2, i2 = facts(f"{i}|{k}", [dict(n=n, on=on) for n in U])
                        print(
                            f"    라인업 대기: {'·'.join(U)} {nm} 최대 {top(n2, f2, chr(124).join((i, k)))} — "
                            + " / ".join(["탈락: " + x for x in n2] + ["걸림: " + x for x in f2] + i2[:1])
                        )
        sys.exit()
    C = M.get("combo") or {}
    T = C.get("tiers") or {}
    bad, ask = [], []
    if MODE == "--odds":
        dec = lambda a: None if a is None else round(1 + (a / 100 if a > 0 else 100 / -a), 2)
        O = C.setdefault("odds", {})
        for key in T:
            i, k = key.split("|")
            if k == "ml":
                O[key] = EY[i]["ml"]["odd"]
                continue
            r = json.load(
                urllib.request.urlopen(
                    urllib.request.Request(
                        f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={S[i]['eid']}", headers={"User-Agent": "Mozilla/5.0"}
                    ),
                    timeout=20,
                )
            )
            pc = (r.get("pickcenter") or [{}])[0]
            s = EY[i][k]["side"]
            v = (
                dec(pc.get("overOdds" if s == "o" else "underOdds"))
                if k == "ou"
                else dec((pc.get("homeTeamOdds" if s == "h" else "awayTeamOdds") or {}).get("spreadOdds"))
            )
            if v:
                O[key] = v
            print(key, O.get(key), "지금 라인", pc.get("spread"), pc.get("overUnder"))
        eye_odds(EY, S)
        if BM:
            fill_bm(C)
        json.dump(ALL, open(TP, "w"), ensure_ascii=False, indent=1)
        sys.exit()
    if not C:
        print("[오류] 1개\n - combo 가 없음")
        sys.exit(1)
    for t in (1, 2, 3):
        n = sum(x["t"] == t for x in T.values())
        if n > LIMIT.get(t, 99):
            bad.append(f"{NAME[t]} {n}개 — 하루 최대 {LIMIT[t]}개")
    for key, x in T.items():
        i, k = key.split("|")
        lb = f"{key} {label(key)} {NAME[x['t']]}"
        W = x.get("wait")
        no, fl, info = facts(key, W["who"] if W else None)
        if W:
            lb += " 대기"
            nn = [w.get("n") for w in W.get("who") or []]
            U = unclear(S[i])
            if EY[i].get("fixed"):
                bad.append(f"{lb}: 픽은 확정됐는데 대기 표시가 남음 — wait 를 지우고 급을 다시 본다")
            if not nn or any(w.get("on") not in ("in", "out") for w in W["who"]):
                bad.append(f"{lb}: 누가 뛰어야(in) 또는 빠져야(out) 하는지 안 적음")
            for n in U:
                if n not in nn:
                    bad.append(f"{lb}: {n} 도 출전 불투명인데 대기 명단에 없음")
            if not any("불투명" in y["st"] and y["n"] in nn for s in "ha" for y in S[i][s]["inj"]):
                bad.append(f"{lb}: 대기 명단에 지금 출전 불투명인 선수가 없음 — 라인업이 정해졌으면 픽부터 확정한다")
            if len(W.get("else") or "") < 10:
                bad.append(f"{lb}: 반대로 정해지면 어떻게 하는지(else) 안 적음")
            if started(i):
                bad.append(f"{lb}: 경기가 시작됐는데 아직 대기 — 급에서 뺀다")
        if BM and k == "ml" and ((C.get("bm") or {}).get(key) or 9) < betman.LOW:
            bad.append(f"{lb}: 배트맨 {C['bm'][key]}배 — 1.2배 아래 승은 급을 주지 않고 combo.low 에 적는다(지침 10-3)")
        if BM and k == "ah" and betman.big(S[i]) and not betman.gathered(EY[i]):
            bad.append(f"{lb}: 강팀 경기 핸디인데 세 확인(eye.big.lean)이 고른 쪽으로 모이지 않음 — 급을 주지 않는다")
        if x.get("free"):
            q = x["free"]
            if W:
                bad.append(f"{lb}: 뛰든 쉬든 픽이 같은데 대기를 달았음 — wait 를 지운다")
            if not q.get("who") or len(q.get("play") or "") < 25 or len(q.get("sit") or "") < 25:
                bad.append(f"{lb}: free 에 선수(who), 뛸 때도 이유가 남는 까닭(play), 쉴 때도 남는 까닭(sit)을 다 적지 않음")
        if W and re.search("그대로|유지|상관없", W.get("else") or ""):
            bad.append(f"{lb}: 반대로 정해져도 급이 그대로면 대기가 아니다 — wait 를 지우고 free 로 적는다(지침 10-1)")
        for z in no:
            bad.append(f"{lb}: 급을 줄 수 없음 — {z}")
        F = x.get("for") or []
        F2 = [
            z for z in F if not re.search("맞대결|상성|상대 전적", (z.get("k") or "") + (z.get("t") or ""))
        ]  # 맞대결 상성은 근거 개수로 세지 않는다(지침 원문 21)
        if len({z.get("k") for z in F2}) < 2:
            bad.append(f"{lb}: 종류가 다른 근거가 2개 미만")
        if D >= "2026-12-31":   # 급을 준 이유는 이어지는 글(say)로 보여 준다(지침 10-4, 12/31 사용자 요청)
            Y = x.get("say") or []; j9 = " ".join(Y)
            if not 2 <= len(Y) <= 4 or any(len(z) < 40 for z in Y): bad.append(f"{lb}: say(급을 준 이유 글)가 없거나 문단 수가 맞지 않음 — 이기는 이유 → 상대의 답과 그 답을 어떻게 보나 → 그래서 왜 이 급인가를 2~4문단으로 잇는다")
            else:
                if any(re.match(r"\s*(\[|- |[가-힣 ]{1,12}:)", z) for z in Y): bad.append(f"{lb}: say 를 이름표로 나눠 적음 — 문장으로 잇는다")
                g9 = re.findall(r"승부급|추가주력급|(?<!추가)주력급", Y[-1])
                if NAME[x["t"]] not in g9: bad.append(f"{lb}: say 마지막 문단에 {NAME[x['t']]} 인 이유가 없음(급이 바뀌었으면 글도 다시 쓴다)")
                r9 = re.search(r"\d+승 ?\d+패|\d+번 중 \d+번|승률|적중", j9)
                if r9: bad.append(f"{lb}: say 에 전적('{r9.group(0)}')을 급의 이유로 적음")
                for w9 in (W or {}).get("who") or []:
                    if w9.get("n") and w9["n"] not in j9: bad.append(f"{lb}: 대기 선수 {w9['n']} 이야기가 say 에 없음")
        for f, nm in (("lose", "지는 그림"), ("over", "그걸 넘는 이유"), ("ask", "되물었을 때의 답")):
            if len(x.get(f) or "") < 20:
                bad.append(f"{lb}: '{nm}'이 비었거나 너무 짧음")
        if len(x.get("against") or []) < 3:
            bad.append(f"{lb}: 반대 이유 3개를 먼저 쓰지 않음")
        if x.get("seen") is None:
            bad.append(f"{lb}: 지는 그림이 최근 경기에서 보였는지(seen) 안 적음")
        if JUDGE:
            j = x.get("judge") or {}
            if j.get("hold") not in HOLD:
                bad.append(
                    f"{lb}: judge 가 없음 — 우리가 이기는 싸움(win), 상대의 답(answer), 그 답이 '없음/줄인다/남는다'(hold), 어떻게(how)를 적고 급을 정한다(지침 10-1-3)"
                )
            else:
                for f, nm, m in (("win", "우리가 이기는 싸움", 40), ("answer", "상대의 답", 15), ("how", "그 답을 어떻게 다루나", 30)):
                    if len(j.get(f) or "") < m:
                        bad.append(f"{lb}: judge.{f}({nm})이 비었거나 너무 짧음")
                rc = re.search(r"\d+번 중 \d+번|\d+승 ?\d+패|라인|배당|핸디를? ?\d|승률|적중", f"{j.get('win')} {j.get('how')}")
                if rc:
                    bad.append(f"{lb}: judge 에 기록·라인('{rc.group(0)}')을 이유로 적음 — 누가 누구를 어떻게 이기는지로 쓴다")
            rf = next((m.group(0) for z in F for m in [re.search(r"\d+번 중 \d+번|\d+승 ?\d+패|핸디를? ?\S{1,3} ?번|승률|적중", z.get("t") or "")] if m), None)
            if rf:
                bad.append(
                    f"{lb}: 근거(for)에 전적('{rf}')을 적음 — 누가 있을 때·없을 때 몇 승 몇 패는 급의 이유가 아니다. 매치업과 흐름으로 쓴다(지침 10-1-4)"
                )
            if k == "ml":  # 역배승에 급이 있으면 플핸도 최소 같은 급
                a = EY[i]["ah"]
                plus = (a["hv"] if a["side"] == "h" else -a["hv"]) > 0
                if plus and a["side"] == EY[i]["ml"]["side"] and not ((T.get(f"{i}|ah") or {}).get("t") or 9) <= x["t"]:
                    bad.append(f"{lb}: 역배승에 급이 있는데 같은 팀 플핸의 급이 없거나 더 낮음(지침 10-1-4)")
            if x["t"] == 1 and x.get("seen"):
                bad.append(f"{lb}: 지는 그림이 최근 실제로 나온 픽은 승부급을 주지 않는다")
        tot = len(fl) + (1 if x.get("seen") else 0)
        if NEW:
            c, y = ceiling(key, tot)
            if x["t"] < c:
                bad.append(
                    f"{lb}: 최대 {NAME[c]} — {y}{' (승부급은 좋은 근거와 걸리는 것 0개가 다 있어야 함)' if x['t'] == 1 and c == 2 and not JUDGE else ''} → 급을 내린다"
                )
        elif tot > ALLOW[x["t"]]:
            bad.append(
                f"{lb}: 걸린 것 {tot}개(허용 {ALLOW[x['t']]}) — {'; '.join(fl + (['지는 그림이 최근 실제로 나옴'] if x.get('seen') else []))} → 급을 내린다"
            )
        for z in fl:
            ask.append(f"{lb}: '{z}'에 대한 답이 over 에 있는가")
    nod = [i for i, e in EY.items() if i in S and not started(i) and any(e.get(k) and not e[k].get("odd") for k in ("ah", "ou"))]
    if nod:
        ask.append(f"총평픽 표에 핸디·언오버 배당이 없는 경기: {', '.join(nod)} (--odds 를 돌린다)")
    if BM:
        combos(C, T, bad, ask)
    else:
        BX = C.get("boxes") or []
        O = C.get("odds") or {}
        if len(BX) > 2:
            bad.append("메인 박스는 최대 2개")

        def legs(nm, L, allow):
            if len({k.split("|")[0] for k in L}) != len(L):
                bad.append(f"{nm}: 같은 경기 픽이 두 개")
            for k in L:
                if k not in T:
                    bad.append(f"{nm}: {k} 는 급이 없는 픽(참고용)")
                elif T[k]["t"] not in allow:
                    bad.append(f"{nm}: {k} 는 {NAME[T[k]['t']]}이라 이 자리에 못 넣음")
                if (T.get(k) or {}).get("wait"):
                    bad.append(f"{nm}: {k} 는 라인업 대기 — 정해지기 전에는 조합에 넣지 않는다")
                if not O.get(k):
                    bad.append(f"{nm}: {k} 배당이 없음 (--odds 를 돌린다)")

        for b in BX:
            L = b["main"] + ([b["sub"]] if b.get("sub") else [])
            if len(b["main"]) != 2:
                bad.append(f"{b['n']}: 메인은 2폴")
            legs(b["n"], b["main"], (1, 2, 3) if b.get("x") else (1, 2))  # x: 추가주력 조합(지침 10-3)
            if b.get("x") and all((T.get(k) or {}).get("t") in (1, 2) for k in b["main"]):
                bad.append(f"{b['n']}: 두 폴 다 주력급 이상이면 x 를 빼고 메인 박스로 만든다")
            if b.get("sub"):
                legs(b["n"], L, (1, 2, 3))
            if NEW and all(O.get(k) for k in L):
                m = prod(O[k] for k in L)
                if m < MINODD - 1e-9 or (len(L) == 3 and m <= MINODD):
                    bad.append(f"{b['n']}: {len(L)}폴 배당 {m:.2f} — 최소 {MINODD:g}배. 급 있는 픽으로 바꾸거나 세 번째 폴을 더한다")
            if not any(k.endswith("|ml") for k in L):
                bad.append(f"{b['n']}: 일반승이 하나도 없음")
            if b.get("keep"):
                ask.append(f"{b['n']}: 사용자가 채팅에서 그대로 두라고 한 조합({b['keep']})")  # keep: 사용자가 직접 말했을 때만 쓴다
            if len(b.get("why") or "") < 20:
                bad.append(f"{b['n']}: 이 조합을 고른 이유가 없음")
        if len(BX) == 2 and set(BX[0]["main"]) & set(BX[1]["main"]):
            bad.append("두 박스 메인에 같은 픽")
        if BX and D >= "2026-12-30":  # 3배는 멈추는 선이 아니다: 급 있는 픽이 남았는데 세 번째 폴이나 두 번째 박스를 안 만들었는가
            used = {x.split("|")[0] for b in BX for x in b["main"] + ([b["sub"]] if b.get("sub") else [])}
            left = [x for x in T if x.split("|")[0] not in used and not T[x].get("wait") and not started(x.split("|")[0])]
            for b in BX:
                if not b.get("sub") and not b.get("keep") and left and not any(started(x.split("|")[0]) for x in b["main"]):
                    bad.append(f"{b['n']}: 급 있는 픽 {', '.join(left)} 이(가) 남았는데 두 폴에서 멈춤 — 세 번째 폴로 넣는다(지침 10-3 '3배는 멈추는 선이 아니다')")
            if len(BX) == 1 and len({x.split("|")[0] for x in T if not T[x].get("wait") and not started(x.split("|")[0])}) >= 4:
                ask.append("급 있는 픽이 네 경기 이상 — 두 번째 박스를 만들 수 있는지 본다(지침 10-3)")
        if not BX and D >= "2026-12-26":  # 주력급이 없어도 추가주력급끼리 묶는다(사용자 요청)
            R = [k for k, x in T.items() if not x.get("wait") and not started(k.split("|")[0])]
            P2 = [(a, b) for n, a in enumerate(R) for b in R[n + 1 :] if a.split("|")[0] != b.split("|")[0] and (a.endswith("|ml") or b.endswith("|ml"))]
            if NEW:  # 3배가 되는 두 폴·세 폴이 있을 때만 비운 것을 막는다
                P2 = [
                    c
                    for n in (2, 3)
                    for c in combinations(R, n)
                    if len({k.split("|")[0] for k in c}) == n
                    and any(k.endswith("|ml") for k in c)
                    and all(O.get(k) for k in c)
                    and (prod(O[k] for k in c) >= MINODD if len(c) == 2 else prod(O[k] for k in c) > MINODD)
                ]
                if R and not P2:
                    ask.append("조합 없음 — 급 있는 픽으로 3배가 되는 두 폴·세 폴이 없다. 배당이 다 채워졌는지(--odds) 보고, 정말 없으면 비워 둔다")
            if P2:
                bad.append(f"조합이 비었음 — 추가주력급끼리도 묶는다(지침 10-3, x: true). 묶을 수 있는 조합: {', '.join(' + '.join(p) for p in P2[:4])}")
        if C.get("small"):
            legs("소액 4폴", C["small"]["legs"], (1, 2, 3))
            if len(C["small"]["legs"]) != 4:
                bad.append("소액 조합은 4폴")
    print(f"[오류] {len(bad)}개")
    [print(" -", x) for x in bad]
    print(f"[확인] {len(ask)}개")
    [print(" -", x) for x in ask]
    sys.exit(1 if bad else 0)
