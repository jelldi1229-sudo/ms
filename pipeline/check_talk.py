"""총평 올리기 전 자체 점검: python3 pipeline/check_talk.py YYYY-MM-DD
[오류]가 하나라도 있으면 올리지 않는다. [확인]은 하나씩 사실표(factsheet.py)와 대조해 문장에 이유가 있는지 본 뒤에만 넘긴다.
무엇을 언제부터 보는지는 맨 아래 CHECKS 에 있다. 규칙의 이름은 지침(model/style_guide.md)의 이름과 같다."""

import json, os, re, subprocess, sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recheck as RC, form as FM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = sys.argv[1]
S = json.load(open(f"{ROOT}/site/data/{D}.json"))
M = json.load(open(f"{ROOT}/model/talk_manual.json")).get(D) or {}
GM, EY = M.get("games") or {}, M.get("eye") or {}
bad, ask = [], []
BAN = ["모델", "추천", "등급", "강추", "확실", "예상 점수", "교훈", "확률"]
TAG = ["[일반승]", "[핸디]", "[언오버]"]
sheet = subprocess.run([sys.executable, f"{ROOT}/pipeline/factsheet.py", D], capture_output=True, text=True).stdout
NEWFORM = "2026-12-27"
FIXED = (
    "에이스 대결",
    "주전 매치업",
    "주전 매치업과 에이스 대결",
    "로테이션과 벤치",
    "페이스와 공수 효율",
    "일정·체력·홈원정",
    "벤치",
    "일정",
    "홈원정",
    "결장",
    "흐름",
    "상성",
    "총점 분석",
    "골밑",
)
ADJ = {m[0]: m[1:] for m in re.findall(r"^(\w+)\s+시즌 (\S+) \| 최근10 (\S+) \| 지금 라인업 (\S+)", sheet, re.M)}
REST = {}
cur = None
for l in sheet.splitlines():
    if l.startswith("######## ") and "@" in l:
        cur = l.split()[1]
    m = re.match(r"== (\w+) (홈|원정) \| 휴식 (\d+)일 (\S+) ", l)
    if m:
        REST[cur, "h" if m[2] == "홈" else "a"] = (int(m[3]), m[4])


def started(g):
    """이미 시작한 경기는 고치지 않으므로 보지 않는다."""
    return bool(g.get("start")) and datetime.fromisoformat(g["start"].replace("Z", "+00:00")) <= datetime.now(timezone.utc)


def check_form():
    """모든 날짜: 글의 형식, 금지 표현, 라인·배당, 백투백, 주축 이야기 (지침 0·7·7-3·8장)"""
    for g in S["nba"]:
        i = g["id"]
        P, e, L = GM.get(i), EY.get(i), g["m"]["lines"]
        E = lambda t: bad.append(f"{i}: {t}")
        Q = lambda t: ask.append(f"{i}: {t}")
        if not P or not e:
            E("글이나 픽이 없음")
            continue
        if [p[: len(t)] for p, t in zip(P[-3:], TAG)] != TAG:
            E("끝 세 문단 형식")
            continue
        ml, ah, ou = P[-3:]
        full = " ".join(P)
        nm = {s: g[s].get("n") or g[s]["k"] for s in "ha"}
        for w in BAN:
            if w in full:
                E(f"금지 표현 '{w}'")
        if L.get("hv") is None or L.get("tv") is None or not L.get("ml"):
            Q("라인·배당이 아직 없음 — 나온 뒤 다시 점검")
            continue
        s, hv = e["ah"]["side"], e["ah"]["hv"]
        fav = "h" if L["hv"] < 0 else "a"
        give = hv < 0 if s == "h" else hv > 0
        if not re.search(rf"{'마핸' if give else '플핸'} {abs(hv):g}", ah):
            E(f"핸디 문단에 픽({'마핸' if give else '플핸'} {abs(hv):g})이 없음")
        if not re.search(rf"{'오버' if e['ou']['side']=='o' else '언더'} {e['ou']['tv']:g}", ou):
            E("언오버 문단과 픽이 다름")
        odd = L["ml"][0 if e["ml"]["side"] == "h" else 1]
        if not e.get("fixed"):
            if hv != L["hv"]:
                E(f"초안 핸디 라인이 옛 숫자({hv} → 지금 {L['hv']})")
            if e["ou"]["tv"] != L["tv"]:
                E(f"초안 기준점이 옛 숫자({e['ou']['tv']} → 지금 {L['tv']})")
            if abs(e["ml"]["odd"] - odd) > 0.12:
                E(f"일반승 배당이 옛 숫자({e['ml']['odd']} → {odd})")
        if give and e["ml"]["side"] != s:
            E("마핸 팀과 일반승 팀이 다름")
        if e["ml"]["side"] != fav:
            Q("일반승이 역배 — 이길 그림이 있는가, 배당 때문은 아닌가")
        pk = (g["m"].get("pa") or {}).get("pick") or g["m"].get("pick") or {}
        for mk, para in (("ah", ah), ("ou", ou)):
            v = (pk.get(mk) or {}).get("side")
            if v and ("모두" in para.split("사이트 픽")[-1]) != (v == e[mk]["side"]) and "사이트 픽" in para:
                E(f"{TAG[1] if mk=='ah' else TAG[2]} '사이트 픽·분석 픽' 문장이 실제와 다름")
            if v and re.search(r"둘 다|모두 모델과 같은", e.get("model", "")) and v != e[mk]["side"]:
                E("eye.model 설명이 실제와 다름")
        for k, key in (("items", s), ("ou_items", e["ou"]["side"])):
            f = [x["fav"] for x in e[k]]
            mine, opp = f.count(key), len([x for x in f if x not in (key, "=")])
            if opp > mine and not e.get("flip"):
                Q(f"{k}: 반대 항목({opp})이 내 픽 항목({mine})보다 많은데 뒤집은 이유가 없음")
        a = ADJ.get(i)
        if a:
            need = -L["hv"]
            vals = [float(x) for x in a if x != "없음"]
            against = [v for v in vals if (v < need) == (s == "h")]
            if len(against) == len(vals):
                Q(f"상대 보정 검산 {a} 이 모두 픽과 반대(홈 라인 {need:+}) — 덮는 이유가 글에 있는가")
        for t in "ha":
            o = "a" if t == "h" else "h"
            r = REST.get((i, t))
            if r and r[0] == 0:
                if "백투백" not in full:
                    E("백투백 팀이 있는데 글에 없음")
                if t == s or t == e["ml"]["side"]:
                    Q(f"백투백 팀({r[1]}, 상대 휴식 {REST[i, o][0]}일)을 골랐음 — 일정을 덮는 이유가 결론 문단에 있는가")
            for x in g[t]["inj"]:
                if x.get("rot") and (x["pts"] or 0) >= 8 and x["n"].split()[-1] not in full:
                    E(f"주축 {x['n']}({x['st']}) 이야기가 없음")
                if x.get("rot") and "불투명" in x["st"] and e.get("fixed"):
                    Q(f"확정 픽인데 {x['n']} 출전 불투명")
        for para in (ml, ah, ou):
            for m in re.findall(r"[^.]*?(?:\d+승 (?:무패|\d+패)|\d+전 전[승패]|\d+번 중 \d+번|\d+경기 중 \d+)[^.]*\.", para):
                Q(f"{para[:5]} 기록 근거 — 상대·일정·멤버가 오늘과 닮았나: {m.strip()[:90]}")
            if not re.search(r"조심할 점|위험|변수|불안 요소|부담|걸리는|다면|만큼만", para):
                Q(f"{para[:5]} 조심할 점이 없음")


def check_lineup():
    """예상 선발을 실제로 보고 적었는가, 고정된 경기인가 (9장 0번, 원문 25·27)"""
    from datetime import datetime, timezone, timedelta

    KST = timezone(timedelta(hours=9))
    NOW = datetime.now(KST)
    for g in S["nba"]:
        i, e = g["id"], EY.get(g["id"])
        if not e or started(g):
            continue
        u = e.get("lineup") or {}
        if any(len(u.get(s) or []) != 5 for s in "ha") or not u.get("src") or u.get("state") not in ("예상", "확정"):
            bad.append(f"{i}: 선발을 적지 않음 — `python3 pipeline/rw.py D --fresh` 로 로토와이어 선발을 받아 두 팀 5명씩 eye.lineup 에 적는다")
            continue
        try:
            old = (NOW - datetime.strptime(u["at"], "%Y-%m-%d %H:%M").replace(tzinfo=KST)).total_seconds() / 3600
        except Exception:
            bad.append(f"{i}: lineup.at(선발 확인 시각)이 없음")
            continue
        LS = RC.state(g, GM.get(i), e, NOW)  # 원문 25: 고정된 경기는 다시 안 봐도 되고, 고정이 풀린 경기는 그냥 못 넘어간다
        if LS[0] == "고정 풀림":
            bad.append(f"{i}: 고정이 풀림({LS[1]}) — 이 경기를 다시 분석하고, 지금 상태로 다시 고정하거나 eye.lock 을 지운다(지침 원문 25)")
        if LS[0] != "고정" and (old > 3 or old < -0.1):
            bad.append(f"{i}: 선발 확인이 {old:.1f}시간 전 — `python3 pipeline/rw.py D --fresh` 로 지금 다시 본다")
        if u["src"] != "로토와이어" and len(u.get("why") or "") < 10:
            bad.append(f"{i}: 로토와이어를 못 봤으면 이유(why)를 적는다")
        for s in "ha":
            I = {x["n"]: x["st"] for x in g[s]["inj"]}
            for n in u[s]:
                if I.get(n) == "결장" and not next((x.get("flag") for x in g[s]["inj"] if x["n"] == n), ""):
                    bad.append(f"{i}: 선발에 적은 {n} 이(가) 결장 명단에 있음")


def check_flow_who():
    """결장 선수 설명, 소제목 구성, 말투, 총점을 가르는 이유 (원문 1·3·5·6, 언오버도 …)"""
    for g in S["nba"]:
        i, e = g["id"], EY.get(g["id"])
        if not e or started(g):
            continue
        fl = e.get("flow") or {}
        no = [k for k in ("ml", "ah", "ou", "skipped", "recheck") if len(fl.get(k) or "") < 15]
        if no:
            bad.append(f"{i}: eye.flow 가 비었음 {no}")
        body = " ".join((GM.get(i) or [])[:-3])
        W = {x.get("n"): x for x in e.get("who") or []}
        for s in "ha":
            n = g[s]["n"]
            for x in g[s]["inj"]:
                if not (x.get("rot") or "불투명" in x["st"]) or ((x.get("pts") or 0) < 10 and (x.get("min") or 0) < 20):
                    continue
                w = W.get(x["n"]) or {}
                if len(w.get("role") or "") < 15 or len(w.get("why") or "") < 15:
                    bad.append(f"{i}: {n} {x['n']}이(가) 어떤 선수인지(role), 없던 경기를 왜 이기고 졌는지(why)가 eye.who 에 없음")
                if "불투명" in x["st"] and (len(w.get("q") or "") < 10 or w.get("as") not in ("in", "out")):
                    bad.append(f"{i}: {n} {x['n']} 불투명한 이유(q)와 뛸지 안 뛸지 판단(as)이 없음")
                if x["n"].split()[-1] not in body:
                    bad.append(f"{i}: {n} {x['n']} 설명이 앞 문단에 없음")
        if len(fl.get("ou") or "") < 30:
            bad.append(f"{i}: eye.flow.ou 가 너무 짧음 — 총점을 가르는 것을 적는다")
        if not re.search(r"총점|합계|오버|언더", body):
            bad.append(f"{i}: 앞 문단에 총점을 가르는 이유가 없음(지침 맨 앞 '언오버도 똑같이 깊게')")
        lt = (GM.get(i) or [""])[-1]
        if re.search(r"평균 \d{3}점|번(?:이나)? (?:오버|언더|기준점)", lt) and not re.search(r"속도|공격 횟수|골밑|자유투|리바운드|3점|느린|빠른", lt):
            ask.append(f"{i}: 언오버 근거가 평균·횟수뿐 — 왜 그 점수가 났고 오늘도 그런지")
        if D >= NEWFORM:  # 12/27 사용자가 고른 글 구성: 가르는 요소마다 소제목 → 마지막에 총평 (지침 맨 앞 "글은 이렇게 쓴다")
            P = GM.get(i) or []
            H = [p[3:].strip() for p in P if p.startswith("## ")]
            if not P or not P[0].startswith("## ") or len(H) < 4 or H[-1] != "총평":
                bad.append(f"{i}: 소제목(## )으로 가르는 요소를 나누고 마지막 소제목을 '총평'으로 둔다")
            fx = [h for h in H[:-1] if h in FIXED]
            if fx:
                bad.append(f"{i}: 고정 항목 같은 소제목 {fx} — 이 경기를 가르는 것으로 이름 짓는다")
            for p in P:
                if not p.startswith("## ") and re.search(r"(?:요|죠)\.(?:\s|$)", p):
                    bad.append(f"{i}: 말투가 '~합니다'체가 아님 — {p[:40]}")
                if len(p) > 420:
                    ask.append(f"{i}: 문단이 {len(p)}자로 길다 — 나눈다: {p[:30]}")
        if len(body) < 900:
            bad.append(f"{i}: 앞 문단이 {len(body)}자 — 설득하기에 너무 짧다")
        for q in re.findall(r"[^.]*?최근[^.]*?3점[^.]*?\d+(?:\.\d+)?%[^.]*\.", body):
            if "시즌" not in q:
                ask.append(f"{i}: 최근 3점만 있고 시즌 3점이 옆에 없는지 — {q.strip()[:80]}")
    for w, pat in (("키", r"\d{3}cm"), ("벤치", r"벤치"), ("홈·원정 성적", r"(?:홈|원정)[^.]{0,20}\d+승 \d+패")):
        n = [i for i, P in GM.items() if re.search(pat, " ".join(P[:-3]))]
        if len(GM) >= 4 and len(n) > len(GM) * 0.7:
            ask.append(f"{w} 이야기가 {len(GM)}경기 중 {len(n)}경기에 나옴 — 그 경기를 움직여서 썼나, 틀처럼 넣었나")


def check_matchup():
    """다섯 자리, 라인업 성격, 흐름, 짝 비교, 싸움별 결론, 조합 성적 (원문 12·13·14·15·16·17·18·29·30)"""
    global G24, A24
    for g in S["nba"]:
        i, e = g["id"], EY.get(g["id"])
        if not e or started(g):
            continue
        z = e.get("slots") or {}
        body = " ".join((GM.get(i) or [""])[:-3])
        no = [k for k in "12345" if (z.get(k) or {}).get("edge") not in ("h", "a", "=") or len((z.get(k) or {}).get("why") or "") < 15]
        if no or len(z.get("all") or "") < 40 or z.get("ml") not in ("h", "a", "=") or z.get("ah") not in ("h", "a", "=") or z.get("ou") not in ("o", "u", "="):
            bad.append(f"{i}: 1~5번 비교(eye.slots)가 덜 됨 {no} — flow.py [18]을 읽고 다섯 자리와 전체(all, ml, ah, ou)를 적는다(지침 원문 12)")
            continue
        sh = e.get("shape") or {}  # 원문 13: 번호가 아니라 실제 유형과 조합
        no = [g[t]["n"] for t in "ha" if len(sh.get(t) or "") < 40]
        if no:
            bad.append(
                f"{i}: {'·'.join(no)} 라인업 성격(eye.shape)이 없음 — flow.py [21]을 읽고 투빅·스몰·쓰리가드인지, 번호와 다른 유형, 대신 들어온 선수, 함께 나온 결과를 적는다(지침 원문 13)"
            )
        for t in "ha":
            o5 = [n for n in (e.get("lineup") or {}).get(t) or [] if {x["n"]: x["st"] for x in g[t]["inj"]}.get(n.split("(")[0]) == "결장"]
            if o5 and e.get("fixed"):
                bad.append(f"{i}: 확정 픽인데 선발에 결장 선수 {o5}")
        mh = sh.get("main") or {}  # 원문 15: 메인 핸들러를 구분하고, 라인업의 특징이 이 경기에서 무엇을 바꾸는지
        for t in "ha":
            five5 = [n.split("(")[0] for n in (e.get("lineup") or {}).get(t) or []]
            if mh.get(t) not in five5:
                bad.append(f"{i}: {g[t]['n']} 메인 핸들러(eye.shape.main.{t})를 오늘 선발에서 적는다(지침 원문 15) {five5}")
            elif five5.index(mh[t]) > 2:
                ask.append(
                    f"{i}: {g[t]['n']} 메인 핸들러를 {five5.index(mh[t])+1}번 {mh[t]} 로 적음 — 정말 공을 몰고 시작하는 선수인가, 옆에서 풀어 주는 선수인가. 뉴스로 확인했는가"
                )
        if len(sh.get("so") or "") < 50:
            bad.append(
                f"{i}: 라인업의 특징이 이 경기에서 무엇을 바꾸는지(eye.shape.so)가 없음 — 그 번호에 원래 어떤 선수가 들어갔나 → 얻고 잃는 것 → 상대가 어떻게 받나(지침 원문 15)"
            )
        if D >= "2026-12-31" or e.get("form"):  # 원문 30: 흐름은 컴퓨터가 계산하고 글과 대조한다
            P30 = GM.get(i) or []
            T30 = [x for x in P30 if x.startswith("[")]
            fm = e.get("form") or []
            R30 = {}
            try:
                import duel as DU30, flow as FW30

                if "G24" not in globals():
                    G24 = FW30.load(D)
                    A24 = {t: [d for d in G24 if t in d["teams"]] for t in {t for d in G24 for t in d["teams"]}}
                for q30 in "ha":
                    r30 = FM.read(g, q30, A24[g[q30]["k"]], FW30, DU30.names(g, q30, A24[g[q30]["k"]]))
                    R30[g[q30]["n"]] = (q30, r30["team"], None)
                    for ko30, v30 in r30["p"].items():
                        R30[ko30] = (q30, v30, v30.get("_raw"))
            except Exception as x30:
                ask.append(f"{i}: 흐름 계산을 못 함({x30}) — flow.py [30]으로 직접 확인")
            if len(fm) < 3 or len({f30.get("stat") for f30 in fm}) < 2 or all("3점" in (f30.get("stat") or "") for f30 in fm):
                bad.append(f"{i}: 지침 어김 — 흐름 읽기(eye.form)가 세 개 미만이거나 3점만 봄. flow.py [30]을 읽고 선수와 팀, 여러 스탯으로 적는다(원문 30)")
            SH = r"직전|[두세네] ?경기|[두세네] ?번"
            LO = r"열 ?경기|열다섯 ?경기|시즌"
            sd30 = set()
            for f30 in fm:
                w30, st30 = f30.get("who") or "", f30.get("stat") or ""
                rr30 = R30.get(w30)
                if not R30:
                    break
                if not rr30 or st30 not in rr30[1]:
                    bad.append(f"{i}: 지침 어김 — eye.form 의 '{w30} {st30}'은(는) 흐름표에 없음(원문 30)")
                    continue
                v30, l30 = rr30[1][st30]
                qq30 = f30.get("q") or ""
                sd30.add(rr30[0])
                if f30.get("flow") != l30:
                    bad.append(f"{i}: 지침 어김 — {w30} {st30} 흐름은 '{l30}'인데 '{f30.get('flow')}'(이)라고 읽음(원문 30)")
                if len(qq30) < 20 or not any(qq30 in x for x in P30):
                    bad.append(f"{i}: 지침 어김 — {w30} {st30} 흐름을 말한 문장이 글에 없음(원문 30)")
                    continue
                if not re.search(SH, qq30) or not re.search(LO, qq30):
                    bad.append(f"{i}: 지침 어김 — {w30} {st30}: 짧은 구간(직전~4경기)과 긴 구간(10·15경기·시즌)을 같이 말하지 않음 — '{qq30[:35]}…'(원문 30)")
                ok30 = [y30 for kk30, vv30 in rr30[1].items() if kk30 != "_raw" for y30 in vv30[0].values() if y30 is not None] + [
                    y30 for yy30 in (rr30[2] or {}).values() for y30 in yy30
                ]
                for nn30, uu30 in re.findall(r"(\d+(?:\.\d+)?)(%|점|개)", re.sub(r"상대 3점|팀 3점|3점 성공률|의 3점", "", qq30)):
                    if not any(abs(abs(y30) - float(nn30)) <= 0.6 for y30 in ok30):
                        bad.append(f"{i}: 지침 어김 — {w30} {st30} 문장의 숫자 {nn30}{uu30} 이(가) 흐름표에 없음(원문 30)")
                if f30.get("use") and l30 in ("반짝", "주춤", "꾸준"):
                    bad.append(f"{i}: 지침 어김 — {w30} {st30} 은(는) '{l30}'이라 참고만 한다. use 를 비운다(원문 30)")
                for mm30 in f30.get("use") or []:
                    if not any(x.startswith({"ml": "[일반승]", "ah": "[핸디]", "ou": "[언오버]"}[mm30]) and w30.split()[-1] in x for x in T30):
                        bad.append(f"{i}: 지침 어김 — {w30} 흐름을 {mm30} 근거라고 했는데 그 픽 문단에 없음(원문 30)")
            if R30 and fm and sd30 != {"h", "a"}:
                bad.append(f"{i}: 지침 어김 — 흐름을 한 팀만 봄(원문 30)")
            for ko30, rr30 in R30.items():  # 시즌 숫자만 대고 달라진 흐름을 안 말함
                if (
                    rr30[2] is None
                    or "3점" not in rr30[1]
                    or rr30[1]["3점"][1] not in ("상승세", "하락세")
                    or any(f30.get("who") == ko30 and f30.get("stat") == "3점" for f30 in fm)
                ):
                    continue
                for zz30 in re.split(r"(?<=다\.)\s", " ".join(P30)):
                    mm30 = re.search(re.escape(ko30.split()[-1]) + r"[^.]{0,25}3점[^.%]{0,12}?(\d+)%", zz30)
                    if mm30 and abs(float(mm30[1]) - rr30[1]["3점"][0][0]) <= 0.6 and not re.search(SH + r"|최근", zz30):
                        bad.append(f"{i}: 지침 어김 — {ko30} 3점을 시즌 {mm30[1]}%로만 말함. 흐름은 '{rr30[1]['3점'][1]}'(원문 30)")
                        break
            for tg30, mk30 in (("[일반승]", "ml"), ("[핸디]", "ah"), ("[언오버]", "ou")):
                xx30 = next((x for x in T30 if x.startswith(tg30)), "")
                cc30 = (e.get("if") or {}).get(mk30) or ""
                if len(cc30) < 12 or cc30 not in xx30 or not re.search(r"면|만큼만", cc30):
                    bad.append(f"{i}: 지침 어김 — {tg30} 에 '이것만 되면 이 픽이다'라는 조건 문장(eye.if.{mk30})이 없음(원문 30)")
                if re.search(r"databallr|데이터발러|함께 뛴 시간", xx30):
                    bad.append(f"{i}: 지침 어김 — {tg30} 이유에 조합 성적(데이터발러)을 씀. 참고로만 앞 문단에 쓴다(원문 14·30)")
                hh30 = re.search(r"힘줄 (?:승부|경기)|비중을 크게|방향만|신경 ?쓰(?:이|입)", xx30)
                if hh30:
                    bad.append(f"{i}: 지침 어김 — {tg30} 에 자신 없는 말('{hh30[0]}'). 이유와 조건으로 쓰거나 픽을 다시 본다(원문 30)")
        if D >= "2026-12-30" and "날개" in " ".join(GM.get(i) or []):
            bad.append(f"{i}: '날개' 대신 '윙 자원'이라고 쓴다(사용자 요청 12/30)")
        du = e.get("duel") or {}  # 원문 29: 구간별 선수와 4·5번 짝 비교
        if du or D >= "2026-12-31":
            sh9 = [k9 for k9, m9 in (("recent", 80), ("h", 50), ("a", 50), ("why", 40), ("use", 30)) if len(du.get(k9) or "") < m9]
            if sh9 or du.get("edge") not in ("h", "a", "="):
                bad.append(f"{i}: 구간별 선수와 4·5번 짝 비교(eye.duel)가 덜 됨 {sh9} — flow.py [28]·[29]를 읽고 적는다(지침 원문 29)")
            elif len(set(re.findall(r"(두|세|네|다섯|열|2|3|4|5|10) ?경기", du["recent"]))) < 2:
                bad.append(f"{i}: eye.duel.recent 에 구간을 둘 이상 나란히 적지 않음(지침 원문 29)")
        fg = e.get("fights") or {}  # 원문 16: 자리를 합쳐 싸움별 결론
        no = [
            lab
            for z9, lab in (("reb", "리바운드"), ("in", "골밑"), ("out", "외곽"))
            if (fg.get(z9) or {}).get("edge") not in ("h", "a", "=") or len(set(re.findall(r"([1-5])번", (fg.get(z9) or {}).get("why") or ""))) < 2
        ]
        if no or len(fg.get("key") or "") < 30:
            bad.append(
                f"{i}: 싸움별 비교(eye.fights)가 덜 됨 {no} — flow.py [22]를 읽고 두 자리 이상을 합쳐 리바운드·골밑·외곽 싸움이 어디로 기우는지와 갈림길(key)을 적는다(지침 원문 16)"
            )
        rb = fg.get("reb") or {}
        hq = (GM.get(i) or ["", "", ""])[-2]  # 원문 18: 공격 리바운드는 핸디 단독 근거가 못 된다
        if re.search(r"리바운드|두 번째 (?:기회|공격)|놓친 (?:슛|공)", hq):
            if rb.get("use") not in ("덧붙임", "위험"):
                bad.append(f"{i}: [핸디]에 리바운드를 썼는데 eye.fights.reb.use(덧붙임·위험)가 없음 — 단독 근거로 쓰지 않는다(지침 원문 18)")
            elif rb["use"] == "덧붙임" and (len(rb.get("shoot") or "") < 20 or not re.search(r"3점|외곽|바깥|골밑|야투|슛 효율|득점원", hq)):
                bad.append(f"{i}: [핸디]에 리바운드를 근거로 덧붙이려면 슛에서도 앞설 이유(eye.fights.reb.shoot)와 그 문장이 있어야 함(지침 원문 18)")
        for lab9, q9 in (("[일반승]", (GM.get(i) or ["", "", ""])[-3]), ("[핸디]", hq)):
            f9 = re.split(r"(?<=다\.)\s", q9)[1:2]
            if f9 and re.search(r"공격 리바운드|두 번째 (?:기회|공격)|놓친 (?:슛|공)을 다시", f9[0]) and not re.search(r"위험|밀리|부담|걸리는", f9[0]):
                bad.append(f"{i}: {lab9}의 첫 번째 이유가 공격 리바운드 — 슛·실책·일정 같은 다른 이유를 앞에 세운다(지침 원문 18)")
        us = fg.get("use") or {}
        P9 = (GM.get(i) or [])[-3:]  # 원문 17: 힘이 있으면 픽의 근거로, 아니면 위험·참고로
        if any(us.get(m9) not in ("근거", "위험", "참고") for m9 in ("ml", "ah", "ou")) or len(us.get("why") or "") < 40:
            bad.append(
                f"{i}: 라인업 싸움을 픽에 어떻게 썼는지(eye.fights.use)가 없음 — 마켓마다 근거·위험·참고 중 하나와 무엇을 확인했는지(why)를 적는다(지침 원문 17)"
            )
        else:
            for m9, q9 in zip(("ml", "ah", "ou"), P9):
                if us[m9] in ("근거", "위험") and not re.search(
                    r"리바운드|골밑|림어택|포스트업|외곽|바깥|3점|실책|빅맨|센터|날개|윙 자원|윙 수비|포워드|가드|[1-5]번", q9
                ):
                    bad.append(f"{i}: 라인업 싸움이 {m9} 의 {us[m9]}(이)라면서 픽 문단에 없음(지침 원문 17)")
            for m9, v9 in (("ml", e["ml"]["side"]), ("ah", e["ah"]["side"]), ("ou", e["ou"]["side"])):
                if us[m9] == "근거" and (e.get("slots") or {}).get(m9) not in (v9, "="):
                    bad.append(
                        f"{i}: 라인업 싸움을 {m9} 근거로 쓴다면서 방향({(e.get('slots') or {}).get(m9)})이 픽({v9})과 반대 — 픽을 바꾸거나 위험으로 적는다"
                    )
        if not (re.search(r"리바운드[^.]*(?:쪽|기울|앞서|앞섭|팽팽|치열|비슷|낫)", body) and re.search(r"골밑[^.]*(?:쪽|기울|앞서|막|열려|낫|반대|힘)", body)):
            bad.append(f"{i}: 글에 리바운드·골밑 싸움이 어디로 기우는지가 없음(지침 원문 16)")
        for q in (GM.get(i) or [])[:-3]:  # 원문 14: 조합 성적은 그날 상대 상태를 가린 뒤 참고만
            if re.search(r"(?:다섯|조합)[^.]*(?:\d+승|\d+패|모두 (?:이겼|졌)|차로 (?:이겼|졌))", q) and not re.search(
                r"백투백|빠진|빠져|없었|없던|결장|하위권|5할|약한 상대|강한 상대|3점이 유난", q
            ):
                bad.append(f"{i}: 조합 성적을 쓰면서 그날 상대 상태를 안 밝힘(지침 원문 14) — {q[:40]}")
        for q in (GM.get(i) or [])[-3:]:
            if re.search(r"(?:조합|선발 다섯|다섯이 함께)[^.]*(?:\d+승|\d+패|\d+전)", q):
                bad.append(f"{i}: 픽 문단에 조합의 승패를 근거로 씀 — 성적은 참고 정도다. 그 라인업이 만드는 싸움을 근거로 쓴다(지침 원문 14·17) — {q[:30]}")
        nm12 = {v[0].split()[-1] for t in "ha" for v in (g[t].get("roster") or {}).values()}  # 번호만 세지 않고 그 자리 선수 이름이 뒤따라야 한다
        miss = [
            k
            for k in "12345"
            if not any(any(n in body[m.end() : m.end() + 90] for n in nm12) for m in re.finditer(rf"(?<!\d){k}번(?! ?(?:중|모두|연속|째))", body))
        ]
        if miss:
            bad.append(f"{i}: 글에 {'·'.join(miss)}번 자리에서 누가 누구를 만나 어떤지 이야기가 없음(지침 원문 12)")
        P3 = GM.get(i)[-3:]
        for mk, v, para in (("ml", e["ml"]["side"], P3[0]), ("ah", e["ah"]["side"], P3[1]), ("ou", e["ou"]["side"], P3[2])):
            if z[mk] not in ("=", v):
                ask.append(f"{i}: 1~5번 비교는 {mk} 픽과 반대({z[mk]}) — 총평에 위험으로 썼는가")
        for s in "ha":
            for x in ((((g["m"].get("pa") or {}).get("nx") or {}).get(s) or {}).get("sc") or {}).get("slots") or []:
                if x.get("out"):
                    ask.append(f"{i}: 자리표의 {x['n']} 은(는) 결장 — 실제 나올 선수로 바꿔 썼는가")


def check_pick():
    """맞대결, 반대 기록, 영향 순서, 흥미로운 기록, 핸디 네 칸, 벌리는 힘, 증거 문장, 팀 농구, 약한 픽 다시 보기 (원문 19·20·21·22·23·24·26, 29일 복기, 절대 규칙)"""
    global G24, A24
    for g in S["nba"]:
        i, e = g["id"], EY.get(g["id"])
        if not e or not g["m"]["lines"].get("hv") or started(g):
            continue
        hh = e.get("h2h") or {}  # 원문 21: 지난 시즌·플레이오프까지 맞대결 상성을 봤는가
        if not isinstance(hh.get("games"), int) or hh.get("use") not in ("힘을 보탬", "위험", "참고") or len(hh.get("why") or "") < 40:
            bad.append(f"{i}: 맞대결 상성(eye.h2h)이 없음 — flow.py [24]를 읽고 games, use, why 를 적는다(지침 원문 21)")
        elif (
            hh["games"] and hh["use"] == "힘을 보탬" and not any("맞대결" in x or "만난" in x or "만나 " in x for x in GM.get(i) or [] if not x.startswith("["))
        ):
            bad.append(f"{i}: 두 시즌 맞대결이 {hh['games']}번 있는데 총평에 한 줄도 없음(지침 원문 21)")
        n21 = (
            sum({r21[1], r21[2]} == {g["h"]["k"], g["a"]["k"]} for r21 in PV21)
            if (PV21 := json.load(open(f"{ROOT}/model/backfill/prev_games.json"))["rows"])
            else 0
        )
        if not re.search("홈", hh.get("place") or "") or not re.search("원정", hh.get("place") or ""):
            bad.append(f"{i}: 맞대결을 홈·원정과 같이 안 봄(eye.h2h.place) — 어디서 만났는지, 오늘 홈팀이 홈에서·원정팀이 원정에서 강한지 적는다(지침 원문 21)")
        for x21 in GM.get(i) or []:
            f21 = [z for z in re.split(r"(?<=다\.)\s", x21) if "선택합니다" not in z and "쪽을 봅니다" not in z and "근거가 약한 픽" not in z]
            if x21.startswith(("[일반승]", "[핸디]")) and f21 and re.search("맞대결|상대 전적|상성", f21[0]):
                bad.append(f"{i}: {x21[:5]} 의 첫 이유가 맞대결 상성 — 확신을 더하는 용도로만 쓴다(지침 원문 21)")
        if isinstance(hh.get("games"), int) and hh["games"] < n21:
            bad.append(f"{i}: 지난 시즌 맞대결만 {n21}번인데 {hh['games']}번만 봄 — 지난 시즌·플레이오프까지 본다(지침 원문 21)")
        if len(e.get("counter") or "") < 20:
            bad.append(f"{i}: 반대 기록을 저울질에 올렸는지(eye.counter) 안 적음 — 글에는 안 써도 분석에는 쓴다(지침 원문 22)")
        for x22 in GM.get(i) or []:
            if re.search("참고만 합니다|언더에는 반대|오버에는 반대|반대를 가리킵니다|확신을 올리는 데는 쓰지", x22):
                bad.append(f"{i}: 픽에 힘이 안 되는 기록을 글에 씀 — '{x22[:30]}…' 뺀다(지침 원문 22)")
        bk = e.get("breaker") or {}  # 원문 23: 픽을 뒤집을 만한 반대 기록을 확인했는가
        if (
            len(bk.get("rec") or "") < 12
            or bk.get("now") not in ("같음", "다름", "일부")
            or bk.get("verdict") not in ("바꿈", "약하게", "유지")
            or len(bk.get("why") or "") < 40
        ):
            bad.append(f"{i}: 픽을 뒤집을 만한 반대 기록 확인(eye.breaker)이 없음 — 가장 센 것 하나와 누가 뛴 기록인지, 판단을 적는다(지침 원문 23)")
        elif bk["verdict"] == "바꿈" and not e.get("prev"):
            bad.append(f"{i}: 반대 기록 때문에 바꾼다고 적었는데 바꾼 픽(prev)이 없음(지침 원문 23)")
        od = e.get("order") or []  # 원문 24: 영향이 큰 순서로 놓았는가
        if not 3 <= len(od) <= 5 or any(z.get("side") not in ("h", "a") or not z.get("k") or len(z.get("why") or "") < 15 for z in od):
            bad.append(f"{i}: 승패 요소를 영향이 큰 순서로 안 적음(eye.order 3~5개, k·side·why) — flow.py [26] (지침 원문 24)")
        else:
            try:
                sys.path.insert(0, f"{ROOT}/pipeline")
                import detail as DT24, flow as FW24

                if "G24" not in globals():
                    G24 = FW24.load(D)
                    A24 = {t: [d for d in G24 if t in d["teams"]] for t in {t for d in G24 for t in d["teams"]}}
                V24 = sorted(DT24.order_calc(g, A24, D).items(), key=lambda x: -abs(x[1]))
                K24 = {z["k"]: z["side"] for z in od[:3]}
                for k24, v24 in V24[:2]:
                    if abs(v24) >= 1 and K24.get(k24) != ("h" if v24 > 0 else "a"):
                        bad.append(
                            f"{i}: 영향이 큰 '{k24}'({'홈' if v24 > 0 else '원정'} 쪽 {abs(v24)}점)이 eye.order 앞 세 칸에 없거나 방향이 다름(지침 원문 24)"
                        )
                if od[0]["side"] != (e.get("ml") or {}).get("side") and len(e.get("over") or "") < 30:
                    bad.append(f"{i}: 가장 큰 요소가 일반승 픽과 반대인데 그걸 넘는 이유(eye.over)가 없음(지침 원문 24)")
            except Exception as x24:
                ask.append(f"{i}: 영향 크기 계산을 못 함({x24}) — flow.py [26]으로 직접 확인")
        for x24 in GM.get(i) or []:
            if x24[:1] != "[":
                continue
            for z24 in re.split(r"(?<=다\.)\s", x24):
                if (
                    re.search(r"(3점|외곽|바깥 ?슛).{0,25}(터[지져질]|식[으어었는을]|뜨거[운우워])", z24)
                    and not re.search("위험|경우|변수|조심|되돌|걷어|거품|않|다면|기만 하면|만큼만", z24)
                    and not any(
                        "3점" in (f24.get("stat") or "")
                        and f24.get("flow") in ("상승세", "하락세")
                        and f24.get("use")
                        and (f24.get("who") or "?").split()[-1] in z24
                        for f24 in e.get("form") or []
                    )
                ):
                    bad.append(f"{i}: {x24[:5]} 그날 3점이 터진다·식는다를 근거로 씀 — '{z24[:35]}…' 개수(시도 수와 외곽 수비)로 쓴다(지침 원문 24)")
        nt = e.get("notes")  # 원문 22: 흥미로운 기록을 핸디와 상대 쪽까지 한 쌍으로 썼는가
        if isinstance(nt, dict) and len(nt.get("none") or "") >= 20:
            pass
        elif not isinstance(nt, list) or not 1 <= len(nt) <= 3:
            bad.append(f"{i}: 흥미로운 기록(eye.notes)이 없거나 3개를 넘음 — flow.py [25]를 읽고 1~3개, 없으면 none 에 이유(지침 원문 22)")
        else:
            for z22 in nt:
                if len(z22.get("q") or "") < 8 or not any(z22["q"] in x for x in GM.get(i) or []):
                    bad.append(f"{i}: 흥미로운 기록 '{(z22.get('q') or '')[:25]}'이 총평에 없음(지침 원문 22)")
                if not isinstance(z22.get("n"), int) or not z22.get("cover") or len(z22.get("other") or "") < 10 or z22.get("dir") != "같은 쪽":
                    bad.append(
                        f"{i}: 흥미로운 기록에 경기 수(n)·핸디 결과(cover)·상대 쪽(other)·방향(dir) 중 빠진 것이 있거나 픽과 같은 쪽이 아님 — 힘이 되는 기록만 글에 쓴다(지침 원문 22)"
                    )
        q = e.get("side") or {}
        gv = "h" if g["m"]["lines"]["hv"] < 0 else "a"
        cell = {
            "마핸이 될 이유": (q.get("give") or {}).get("yes"),
            "마핸이 안 될 이유": (q.get("give") or {}).get("no"),
            "플핸이 버틸 이유": (q.get("take") or {}).get("hold"),
            "플핸이 무너질 이유": (q.get("take") or {}).get("fall"),
        }
        no = [k9 for k9, v9 in cell.items() if not v9 or any(len(x) < 12 for x in v9)]
        if no or len(q.get("why") or "") < 40 or q.get("pick") not in ("h", "a"):
            bad.append(f"{i}: 마핸·플핸 저울(eye.side)이 덜 됨 {no} — flow.py [23]을 읽고 네 칸과 pick, why 를 적는다(지침 원문 19)")
            continue
        pc, rc = q.get("picture") or {}, q.get("record") or {}
        CNT = r"(?:\d+|[한두세네열스무서른마흔다섯여섯일곱여덟아홉]+) ?(?:경기|번) (?:중|가운데)|\d+/\d+"  # 원문 20: 그림으로 고르고 기록은 힘을 보태거나 뺀다
        if (
            pc.get("side") not in ("h", "a")
            or len(pc.get("why") or "") < 40
            or rc.get("side") not in ("h", "a", "=")
            or rc.get("effect") not in ("힘을 보탬", "저울질", "약하게", "영향 없음")
            or len(rc.get("why") or "") < 20
        ):
            bad.append(f"{i}: 핸디를 그림(eye.side.picture)과 기록(eye.side.record)으로 나눠 적지 않음(지침 원문 20)")
            continue
        if re.search(CNT, pc["why"]):
            bad.append(f"{i}: 그림의 이유에 횟수 기록이 들어감 — 매치업·흐름·일정으로만 적는다(지침 원문 20)")
        if pc["side"] != q["pick"] and rc["effect"] != "저울질":
            bad.append(f"{i}: 그림은 {pc['side']} 인데 저울은 {q['pick']} — 기록만으로 뒤집지 않는다(지침 원문 20)")
        h20 = next((x for x in GM.get(i) or [] if x.startswith("[핸디]")), "")
        f20 = re.split(r"(?<=다\.)\s", h20)
        f20 = [x for x in f20[1:] if "근거가 약한" not in x and "쪽을 봅니다" not in x and "선택합니다" not in x]
        if f20 and re.search(CNT, f20[0]) and not re.search(r"수비|공격|외곽|바깥|3점|골밑|리바운드|실책|휴식|백투백|가드|센터|빅맨|날개|흐름", f20[0]):
            (ask if q.get("keep") else bad).append(f"{i}: [핸디]의 첫 이유가 횟수 기록 — 경기 그림의 이유로 시작한다(지침 원문 20)")
        if rc["side"] not in ("=", e["ah"]["side"]) and rc["effect"] == "약하게" and "근거가 약한 픽" not in h20:
            (ask if q.get("keep") else bad).append(f"{i}: 핸디 기록이 픽과 반대라 약하게 본다면서 글에는 약하다고 안 씀(지침 원문 20)")
        if rc["side"] not in ("=", e["ah"]["side"]) and rc["effect"] == "힘을 보탬":
            bad.append(f"{i}: 핸디 기록이 픽과 반대인데 힘을 보탠다고 적음(지침 원문 20)")
        if D >= "2026-12-30":  # 29일 복기에서 더한 확인: 이기는 힘이 점수 차도 벌리나, 결장 팀의 남은 선수와 벤치를 봤나
            sc = e.get("stretch") or {}
            ms = (e.get("ml") or {}).get("side")
            tk = "a" if gv == "h" else "h"
            if sc.get("can") not in ("벌린다", "반반", "못 벌린다") or len(sc.get("k") or "") < 2 or len(sc.get("why") or "") < 40:
                bad.append(f"{i}: 승리의 첫 이유가 점수 차까지 벌릴 힘인지 안 적음(eye.stretch) — flow.py [27] (지침 29일 복기 ①)")
            elif sc["can"] == "벌린다" and ms == gv and e["ah"]["side"] == tk:
                bad.append(f"{i}: 이기는 힘({sc['k']})이 점수 차도 벌린다고 적고 반대쪽 플핸을 고름(지침 29일 복기 ①)")
            elif sc["can"] == "못 벌린다" and ms == gv and e["ah"]["side"] == gv:
                bad.append(f"{i}: 이기는 힘이 점수 차는 못 벌린다고 적고 마핸을 고름(지침 29일 복기 ①)")
            if sc.get("can") == "반반" and len(sc.get("stop") or "") < 25:
                bad.append(
                    f"{i}: 점수 차가 '반반'이라면서 상대가 그 힘을 무엇으로 막는지(eye.stretch.stop) 안 적음 — 못 대면 '벌린다'이다(지침 '확인의 답이 픽을 정한다' 1)"
                )
            ko27 = [y["n"] for y in g[tk]["inj"] if y["st"] == "결장" and (y.get("pts") or 0) >= 10]
            lf = e.get("left") or {}
            if ko27:
                if (
                    len(lf.get("match") or "") < 25
                    or not re.search(r"\d", lf.get("bench") or "")
                    or len(lf.get("why") or "") < 25
                    or lf.get("hold") not in ("버틴다", "못 버틴다")
                ):
                    bad.append(
                        f"{i}: 핸디를 받는 팀에 {', '.join(ko27)} 결장 — 남은 선수의 매치업, 벤치 득점, 버티는지(eye.left 의 match, bench, why, hold)를 픽 전에 답한다. flow.py [27] (지침 29일 복기 ②)"
                    )
                elif lf["hold"] == "버틴다" and sc.get("can") == "벌린다" and ms == gv:
                    bad.append(f"{i}: 이기는 힘은 '벌린다', 결장 팀은 '버틴다' — 오늘 더 크게 작용하는 쪽 하나로 정한다(지침 '확인의 답이 픽을 정한다' 2)")
                elif lf["hold"] == "버틴다" and e["ah"]["side"] == gv:
                    bad.append(f"{i}: 결장 팀이 남은 선수와 벤치로 버틴다고 적고 마핸을 고름(지침 '확인의 답이 픽을 정한다' 2)")
            ob = e.get("obey") or {}
            P1 = GM.get(i) or []
            cut = next((n for n, x in enumerate(P1) if x == "## 총평"), len(P1))
            B1 = [x for x in P1[:cut] if not x.startswith("## ")]
            seen = set()  # 절대 규칙: 지켰다는 증거는 글에 있는 문장이다
            need = {
                "승패": None,
                "핸디": None,
                "언오버": ("점", "기준점", "속도", "공격", "합계"),
                "결장": None,
                "다섯 자리": None,
                "싸움": ("리바운드", "골밑", "외곽", "3점"),
                "일정": ("쉬", "쉰", "휴식", "연속", "이동", "날아", "원정", "홈"),
                "기록": None,
            }
            for k9, words in need.items():
                v9 = ob.get(k9) or ""
                if v9.startswith("없음:"):
                    if k9 not in ("결장", "기록", "일정") or len(v9) < 25:
                        bad.append(f"{i}: 지침 어김 — '{k9}'을(를) 없다고 적을 수 없거나 이유가 짧음(절대 규칙)")
                    if k9 == "결장" and any(
                        y["st"] == "결장" and ((y.get("min") or 0) >= 20) or "불투명" in y["st"] and (y.get("min") or 0) >= 20
                        for q9 in "ha"
                        for y in g[q9]["inj"]
                    ):
                        bad.append(f"{i}: 지침 어김 — 주축 결장이 있는데 '결장' 없음이라고 적음(절대 규칙)")
                    continue
                w9 = next((x for x in B1 if len(v9) >= 15 and v9 in x), None)
                if not w9:
                    bad.append(f"{i}: 지침 어김 — '{k9}'을(를) 지켰다는 문장이 분석 글에 없음(eye.obey 는 글의 문장을 그대로 옮긴다, 절대 규칙)")
                    continue
                if v9 in seen:
                    bad.append(f"{i}: 지침 어김 — '{k9}' 증거가 다른 규칙과 같은 문장(절대 규칙)")
                seen.add(v9)
                if words and not any(z in v9 for z in words):
                    bad.append(f"{i}: 지침 어김 — '{k9}' 증거 문장이 그 이야기가 아님: {v9[:30]}(절대 규칙)")
                if k9 == "다섯 자리" and sum(f"{z}번" in " ".join(B1) for z in "12345") < 5:
                    bad.append(f"{i}: 지침 어김 — 글에 1~5번이 다 없음(원문 12, 절대 규칙)")
            for tg in ("[일반승]", "[핸디]", "[언오버]"):
                c30 = (e.get("if") or {}).get(
                    {"[일반승]": "ml", "[핸디]": "ah", "[언오버]": "ou"}[tg]
                ) or ""  # 원문 30: 위험 대신 "이것만 되면"이라는 조건으로 써도 된다
                if not any(x.startswith(tg) and (any(z in x for z in ("위험", "부담", "조심")) or len(c30) > 12 and c30 in x) for x in P1):
                    bad.append(f"{i}: 지침 어김 — {tg} 문단에 이 픽이 서는 조건(eye.if)이나 가장 큰 위험이 없음(절대 규칙, 원문 30)")
            sy = e.get("style") or {}
            P0 = GM.get(i) or []
            H2 = [n for n, x in enumerate(P0) if x.startswith("## ")] + [len(P0)]
            S1 = " ".join(P0[: H2[1]]) if len(H2) > 1 else ""  # 원문 26: 두 팀의 농구부터 읽었는가
            if any(len(sy.get(k) or "") < 40 for k in ("h", "a", "meet", "recent")) or sy.get("way") not in ("h", "a", "="):
                bad.append(f"{i}: 두 팀이 어떤 농구를 하려는 팀인지(eye.style 의 h, a, meet, recent, way) 안 적음 — flow.py [0 팀의 농구] (지침 원문 26)")
            elif sy["way"] != "=" and sy["way"] not in (ms, e["ah"]["side"]) or sy["way"] != "=" and sy["way"] != e["ah"]["side"]:
                if len(sy.get("but") or "") < 40:
                    bad.append(
                        f"{i}: 팀 농구의 그림은 {sy['way']} 쪽인데 픽은 승 {ms}, 핸디 {e['ah']['side']} — 더 큰 이유(eye.style.but)를 적거나 픽을 다시 본다(지침 원문 26)"
                    )
            S2 = P0[H2[1] + 1] if len(H2) > 2 else ""
            c9 = next((n for n, x in enumerate(P0) if x == "## 총평"), None)
            S9 = (
                " ".join(x for x in P0[c9 + 1 :] if not x.startswith("[")) if c9 is not None else ""
            )  # 앞의 그림을 끝까지 잇는다. 잇는 것이지 픽을 정하는 게 아니다
            for k9, z9, w9 in (
                ("link", S2, "둘째 소제목 첫 문단이 앞의 그림을 이어받지 않음"),
                ("tie", S9, "총평이 앞의 그림을 결론으로 잇지 않음"),
                ("decide", S9, "총평에 그림 말고 실제로 픽을 가른 것이 없음"),
            ):
                if len(sy.get(k9) or "") < 15 or sy[k9] not in z9:
                    bad.append(f"{i}: 지침 어김 — {w9}(eye.style.{k9} 는 그 자리의 문장을 그대로 옮긴다, 지침 원문 26)")
            if sy.get("tie") and sy.get("tie") == sy.get("decide"):
                bad.append(f"{i}: 지침 어김 — 그림을 잇는 문장과 픽을 가른 문장이 같음. 그림으로 픽을 정하지 않는다(지침 원문 26)")
            if sy.get("tie") and (sy["tie"] in S1):
                bad.append(f"{i}: 지침 어김 — 총평이 앞 문장을 그대로 되풀이함(지침 원문 6·26)")
            for k9 in ("승패", "핸디", "언오버"):
                v9 = (e.get("obey") or {}).get(k9) or ""
                if len(v9) >= 15 and v9 in S1:
                    bad.append(f"{i}: 지침 어김 — {k9} 근거를 팀 농구 그림에서 가져옴. 그림으로 픽을 정하지 않는다(지침 원문 26)")
            if (
                any((g[q].get("n") or "").split()[-1] not in S1 for q in "ha")
                or len(S1) < 300
                or sum(w in S1 for w in ("3점", "골밑", "자유투", "속공", "속도", "리바운드")) < 3
            ):
                bad.append(f"{i}: 글의 첫 소제목이 두 팀의 농구에서 시작하지 않음(지침 원문 26·1장)")
            ag = e.get("again") or {}
            for mk, tg in (("ml", "[일반승]"), ("ah", "[핸디]"), ("ou", "[언오버]")):  # 약하다에서 끝내지 않고 반대편에서 다시 분석했는가
                wk = any("근거가 약한" in x for x in GM.get(i) or [] if x.startswith(tg))
                x9 = ag.get(mk) or {}
                sd = (e.get(mk) or {}).get("side")
                if (wk or x9) and (len(x9.get("from") or "") < 80 or len(x9.get("why") or "") < 40 or not x9.get("big")):
                    bad.append(
                        f"{i}: {tg} 가 약한 픽인데 반대편에서 처음부터 다시 분석한 기록(eye.again.{mk} 의 from, big, why)이 없음(지침 '확인의 답이 픽을 정한다' 3)"
                    )
                    continue
                if x9 and x9["big"] != sd:
                    bad.append(f"{i}: {tg} 다시 분석하니 이유가 더 큰 쪽은 {x9['big']} 인데 픽은 {sd} — 픽을 그쪽으로 낸다(지침 '확인의 답이 픽을 정한다' 3)")
                if wk and len(x9.get("half") or "") < 25:
                    bad.append(
                        f"{i}: {tg} 다시 분석하고도 반반인 이유(eye.again.{mk}.half)가 없음 — 한쪽이 분명하면 '근거가 약한 픽'을 뺀다(지침 '확인의 답이 픽을 정한다' 3)"
                    )
        if q["pick"] != e["ah"]["side"]:
            (ask if e.get("fixed") and len(q.get("keep") or "") >= 15 else bad).append(
                f"{i}: 저울은 {q['pick']} 인데 핸디 픽은 {e['ah']['side']} — 더 가능성 높은 쪽을 고른다(지침 원문 19) {q.get('keep') or ''}"
            )
        elif e["ah"]["side"] == gv and not any(
            re.search(r"득실|전력|벌린|벌렸|최근|흐름|공격|수비|벤치|외곽|3점|휴식|실책", x) and not re.search(r"결장|빠져|빠진|없는|없어", x)
            for x in cell["마핸이 될 이유"]
        ):
            bad.append(f"{i}: 마핸을 고른 이유가 상대 결장뿐 — 주는 팀이 스스로 벌릴 이유가 있어야 한다(지침 원문 19)")


def check_absence():
    """빠진 선수만 보지 않고 남은 라인업을 봤는가 (원문 7·11)"""
    for g in S["nba"]:
        i, e = g["id"], EY.get(g["id"])
        if not e or started(g):
            continue
        P = GM.get(i) or [""]
        body = " ".join(P[:-3])
        Y = {x.get("team"): x for x in e.get("gap") or []}
        used = []
        for s in "ha":
            I = {x["n"]: x for x in g[s]["inj"]}
            W = {x.get("n"): x.get("as") for x in e.get("who") or []}
            key = [
                n
                for n, x in I.items()
                if (x["st"] == "결장" or "불투명" in x["st"]) and W.get(n) != "in" and ((x.get("pts") or 0) >= 10 or (x.get("min") or 0) >= 20)
            ]
            if not key:
                continue
            y = Y.get(s)
            if not y:
                bad.append(f"{i}: {g[s]['n']} {'·'.join(key)} 이(가) 빠지는데 남은 라인업(eye.gap)이 없음 — flow.py [20]을 읽고 적는다(지침 원문 11)")
                continue
            if len(y.get("off") or "") < 20 or len(y.get("def") or "") < 20 or len(y.get("why") or "") < 15 or y.get("ou") not in ("o", "u", "="):
                bad.append(f"{i}: {g[s]['n']} gap 에 우리 득점(off)·상대 득점(def)·총점(ou, why)을 따로 적는다")
            ko = {v[0] for v in (g[s].get("roster") or {}).values()}
            f = y.get("fill") or []
            if len(f) < 2 or any(n not in ko or (I.get(n) or {}).get("st") == "결장" for n in f):
                bad.append(f"{i}: {g[s]['n']} gap.fill 에 지금 뛰는 선수 두 명 이상을 로스터 이름 그대로 적는다 {f}")
            elif not any(n.split()[-1] in body for n in f):
                bad.append(f"{i}: {g[s]['n']} 남은 선수({'·'.join(f)}) 이야기가 앞 문단에 없음")
            used.append(y.get("ou"))
        ou = P[-1]
        m = re.search(r"[^.]*(?:빠지|빠진|빠져|빠졌|결장|사라진|공백|잃은)[^.]*\.", ou)
        if m and used:
            if not (re.search(r"실점|내주|내준|내줬|막", ou) and re.search(r"득점|넣", ou)):
                bad.append(f"{i}: [언오버]에서 결장을 들면서 우리 득점과 상대 득점을 둘 다 말하지 않음 — {m[0].strip()[:60]}")
            if e["ou"]["side"] not in used and not re.search(r"(?:근거로|이유로) (?:세지|보지|쓰지)|위험", m[0]):
                ask.append(f"{i}: gap 은 {used} 인데 [언오버]가 결장을 근거로 듦 — {m[0].strip()[:60]}")


def check_basis():
    """'오늘도 통하나' 근거 점검 (9장 3-1)"""
    left = [g["id"] for g in S["nba"] if g["id"] in EY and not started(g)]
    if left:
        r = subprocess.run([sys.executable, f"{ROOT}/pipeline/basis.py", D, "-q", *left], capture_output=True, text=True)
        bad.extend(["근거 점검 " + l[3:] for l in r.stdout.splitlines() if l.startswith(" - ")])
        if r.returncode and "[오류]" not in r.stdout:
            bad.append("근거 점검이 멈춤: " + (r.stderr.strip().splitlines() or ["이유 모름"])[-1])


def scene_bad(i, e, hv, tv):
    """원문 31: 일반승 → 핸디 → 언오버 순서와 이기는 그림(eye.scene). 빠졌거나 세 픽이 예상 점수와 어긋나면 돌려준다."""
    c = e.get("scene") or {}
    w = c.get("ah") or {}
    o = []
    miss = [k for k in ("h", "a", "color", "ou") if len(c.get(k) or "") < 25] + [
        "ah." + k for k in ("build", "chase", "parts", "margin", "priced", "over", "under") if len(w.get(k) or "") < 20
    ]
    if miss:
        return [f"{i}: 이기는 그림(eye.scene)에 {', '.join(miss)} 없음 — flow.py [32]를 읽고 일반승 → 핸디 → 언오버 차례로 적는다(지침 원문 31)"]
    if c.get("ml") != (e.get("ml") or {}).get("side") or w.get("pick") != (e.get("ah") or {}).get("side"):
        o.append(f"{i}: eye.scene 의 승·핸디가 실제 픽과 다름(지침 원문 31)")
    p = c.get("score")
    if not (isinstance(p, list) and len(p) == 2 and all(isinstance(x, (int, float)) for x in p)):
        return o + [f"{i}: eye.scene.score 에 [홈 점수, 원정 점수]가 없음(지침 원문 31)"]
    m = p[0] - p[1]
    u = (e.get("ou") or {}).get("side")
    if (m > 0) != (c.get("ml") == "h"):
        o.append(f"{i}: 예상 점수의 승자가 일반승 픽과 다름(지침 원문 31)")
    if hv is not None and m + hv and (m + hv > 0) != (w.get("pick") == "h"):
        o.append(f"{i}: 예상 점수 차가 핸디 픽과 다름(지침 원문 31)")
    if tv is not None and u and sum(p) != tv and (sum(p) > tv) != (u in ("o", "over", "오버")):
        o.append(f"{i}: 예상 합계가 언오버 픽과 다름(지침 원문 31)")
    return o


def check_scene():
    """일반승 → 핸디 → 언오버 순서와 이기는 그림 (원문 31)"""
    for g in S["nba"]:
        e = EY.get(g["id"])
        if not e or started(g):
            continue
        bad.extend(scene_bad(g["id"], e, g["m"]["lines"].get("hv"), g["m"]["lines"].get("tv")))


def check_read():
    """지침 조각을 다 열었는가 (guide.py 의 확인 번호). 시작 안 한 경기가 있을 때만 본다."""
    import guide

    if not any(g["id"] in EY and not started(g) for g in S["nba"]):
        return
    no = guide.missing(D, M.get("read"))
    if no:
        bad.append(
            f"지침을 다 읽지 않음 — 조각 {no}: `python3 pipeline/guide.py {D} 번호` 로 읽고 끝의 확인 번호를 talk_manual 의 {D}.read 에 적는다(지침 이 문서를 읽는 법)"
        )


def check_headings():
    """경기마다 소제목이 달라야 한다 (원문 6)"""
    from collections import Counter

    c = Counter(p for P in GM.values() for p in P if p.startswith("## ") and p != "## 총평")
    for h, n in c.items():
        if n > 1:
            bad.append(f"소제목 '{h[3:]}'이 {n}경기에 똑같이 나옴")


def check_watch():
    """관전포인트 (사용자 지시 2027-01-01): 경기를 재밌게 보는 글. 픽 이야기는 쓰지 않는다"""
    import re

    W = M.get("watch") or {}
    for g in S["nba"]:
        i = g["id"]
        if i not in GM or started(g):
            continue
        w = W.get(i) or {}
        for k, nm in (("fun", "재미"), ("look", "위주로 볼 것")):
            t = w.get(k) or ""
            if not 60 <= len(t) <= 330:
                bad.append(f"{i}: 관전포인트 watch.{k}({nm})가 없거나 길이가 맞지 않음({len(t)}자, 60~330자) — CLAUDE.md 글쓰기의 관전포인트")
            r = re.search(r"일반승|핸디|마핸|플핸|언오버|언더|오버 |기준점|배당|정배|역배|픽을|픽은|이길 것|이긴다고", t)
            if r:
                bad.append(f"{i}: 관전포인트에 픽 이야기('{r.group(0)}')가 있음 — 재미와 볼 장면만 쓴다")


def check_drop():
    """하락세만으로 핸디·언오버를 고르지 않는다 (원문 32)"""
    import re

    down = r"내려왔|내려오|내려와|내려갔|떨어졌|떨어지|떨어져|낮아졌|식었|식어|느려졌|하락"
    tag = {"ah": "[핸디]", "ou": "[언오버]"}
    for g in S["nba"]:
        i = g["id"]
        if i not in EY or i not in GM or started(g):
            continue
        P = {k: next((p for p in GM[i] if p.startswith(t)), "") for k, t in tag.items()}
        for f in EY[i].get("form") or []:
            for k in ("ah", "ou"):
                if f.get("flow") != "하락세" or k not in (f.get("use") or []):
                    continue
                d = f.get("drop") or {}
                st = str(d.get("stand") or "")
                nm = f"{i}: 지침 어김 — {tag[k]} 에 '{f.get('who')} {f.get('stat')}' 하락세를 이유로 씀."
                if len(str(d.get("why") or "")) < 8 or d.get("today") not in ("남음", "사라짐", "모름"):
                    bad.append(f"{nm} drop 에 why(왜 떨어졌나)와 today(남음/사라짐/모름)를 적는다(원문 32)")
                if len(st) < 15 or not any(st in p for p in P.values()):
                    bad.append(f"{nm} 하락세를 빼도 서는 이유(drop.stand)를 픽 문단의 문장 그대로 적는다. 없으면 반대편에서 다시 분석한다(원문 32)")
                elif re.search(down, st):
                    bad.append(f"{nm} drop.stand 가 또 하락세 이야기다: {st[:40]} (원문 32)")
        for k, p in P.items():
            s = re.split(r"(?<=다\.)\s", p)
            if len(s) > 1 and re.search(down, s[1]):
                ask.append(f"{i}: {tag[k]} 의 첫 이유가 하락세로 보임 — 매치업 이유를 먼저 쓴다(원문 32): {s[1][:50]}")


def check_trend():
    """두 팀의 흐름과 실제 점수, 여러 개면 여러 개인 근거 (원문 33)"""
    import glob
    import re

    docs = []
    for f in glob.glob(os.path.join(ROOT, "model/backfill/docs/e*.json")):
        d = json.load(open(f, encoding="utf-8"))
        if d.get("status") == "closed" and D[:4] >= d["date"][:4] >= str(int(D[:4]) - 1) and d["date"] < D:
            docs.append(d)
    docs.sort(key=lambda d: d["start"])

    def has_run(q, seq):
        n = [int(x) for x in re.findall(r"(\d{2,3})점", re.sub(r"(?:시즌|평균)\s*\d{2,3}점", "", q))]
        return len(n) >= 3 and any(n == seq[b : b + len(n)] for b in range(len(seq) - len(n) + 1))

    for g in S["nba"]:
        i = g["id"]
        if i not in EY or i not in GM or started(g):
            continue
        e, body = EY[i], "\n".join(GM[i])
        for s in "ha":
            t = (e.get("trend") or {}).get(s) or {}
            nm = f"{i}: 지침 어김 — {g[s]['n']} 흐름(eye.trend.{s})"
            q = {k: str(t.get(k) or "") for k in ("long", "scores", "name")}
            for k, v in q.items():
                if len(v) < 10 or v not in body:
                    bad.append(f"{nm} 의 {k} 가 없거나 글의 문장과 다름(원문 33)")
            if q["long"] and not ("시즌" in q["long"] and re.search(r"열다섯 경기|열 경기|1[05]경기", q["long"])):
                bad.append(f"{nm} 의 long 에 시즌과 15·10경기가 없음 — 다섯 경기로 줄이지 않는다(원문 33)")
            G15 = [d for d in docs if g[s]["k"] in (d["home"], d["away"])][-15:]
            pts = [d["score"][g[s]["k"]] for d in G15]
            tot = [sum(d["score"].values()) for d in G15]
            if q["scores"] and not (has_run(q["scores"], pts) or has_run(q["scores"], tot)):
                bad.append(f"{nm} 의 점수가 실제와 다르거나 셋 이상 이어지지 않음. 실제 득점 {pts}, 합계 {tot}(원문 33)")
            if q["name"] and not re.search(r"상승세|하락세|반등|올라|내려|꺾|멈|제자리|꾸준|들쭉날쭉|살아", q["name"]):
                bad.append(f"{nm} 의 name 에 흐름을 말하지 않음(원문 33)")
        for k, tag in (("ah", "[핸디]"), ("ou", "[언오버]")):
            p = next((x for x in GM[i] if x.startswith(tag)), "")
            r = (e.get("reasons") or {}).get(k) or []
            nm = f"{i}: 지침 어김 — {tag} 근거(eye.reasons.{k})"
            if not r:
                bad.append(f"{nm} 가 없음. 근거를 있는 대로 다 적는다(원문 33)")
                continue
            if any(len(str(x.get("q") or "")) < 10 or x["q"] not in p for x in r):
                bad.append(f"{nm} 에 {tag} 문단에 없는 문장이 있음(원문 33)")
            if len({x.get("k") for x in r}) < len(r) or len({x.get("q") for x in r}) < len(r):
                bad.append(f"{nm} 이 겹침 — 서로 다른 이유만 센다(원문 33)")
            if len(r) == 1 and len(str(((e.get("reasons") or {}).get("one") or {}).get(k) or "")) < 10:
                bad.append(f"{nm} 가 하나뿐 — 더 있으면 다 쓰고, 정말 하나면 one 에 이유를 적는다(원문 33)")


def check_rest():
    """쉬는 시간만으로 핸디를 고르지 않는다"""
    import re

    for g in S["nba"]:
        i = g["id"]
        r = ((EY.get(i) or {}).get("reasons") or {}).get("ah") or []
        if r and not started(g) and all(re.search(r"쉬는 (?:시간|동안)|쉴 때|앉는 시간|벤치 시간|벤치 구간", str(x.get("q") or "")) for x in r):
            bad.append(f"{i}: 지침 어김 — [핸디] 근거가 쉬는 시간 이야기뿐. 매치업이나 싸움 같은 다른 이유가 함께 서야 한다(쉬는 시간은 핸디의 단독 근거가 아니다)")


def check_big():
    """강팀 승이 배트맨 1.2배 아래인 경기의 핸디 (강팀 경기 핸디를 보는 순서)"""
    import betman

    if not (M.get("combo") or {}).get("boxes") and sum(not started(g) for g in S["nba"]) >= 2:
        ask.append("조합이 아직 없음 — 급을 줄 픽이 없는 날에도 두 박스를 만든다. 마지막에 조합까지 만들고 check_tier.py 를 돌린다(지침 10-3 맨 위)")
    for g in S["nba"]:
        i = g["id"]
        if i in EY and i in GM and not started(g):
            bad.extend(betman.big_bad(g, EY[i], next((p for p in GM[i] if p.startswith("[핸디]")), "")))


def check_lesson():
    """1/1 복기에서 더한 확인: 식음·뜨거움, 속도, 같은 선수, 적은 경기"""
    import re

    HOT = r"식었|식어|식은|차갑|차가워|주춤|부진|안 들어가|빗나가고 있|뜨겁|뜨거|물올|슛감"
    PACE = r"속도|느리|느린|천천히|공격 횟수|템포|서두르|서두를"
    FEW = r"(?:이틀|사흘|나흘|며칠) 전|직전 경기|지난 경기|지난 맞대결|(?:한|두|세) 경기(?! 연속)|(?<!\d)[123]경기"
    tag = {"ml": "[일반승]", "ah": "[핸디]", "ou": "[언오버]"}
    for g in S["nba"]:
        i = g["id"]
        if i not in EY or i not in GM or started(g):
            continue
        e, nm = EY[i], f"{i}: 지침 어김 —"
        P = {k: next((p for p in GM[i] if p.startswith(t)), "") for k, t in tag.items()}
        teams = {g["h"]["n"], g["a"]["n"]}
        for f in e.get("form") or []:
            w, st, fl, use = f.get("who"), f.get("stat"), f.get("flow"), f.get("use") or []
            if not use or fl not in ("상승세", "하락세"):
                continue
            if w not in teams and st in ("야투", "3점", "2점"):
                bad.append(f"{nm} '{w} {st} {fl}'을 이유로 셈. 선수의 슛 성공률은 다음 경기에 시즌으로 돌아온다. use 를 비우고 시도·역할로 본다(1/1 복기 1)")
            elif w not in teams and st == "득점" and not re.search(r"시도|출전|\d분|역할|선발|공을 (?:더|많이|오래)|자유투", str(f.get("by") or "")):
                bad.append(f"{nm} '{w} 득점 {fl}'을 이유로 쓰려면 by 에 슛 시도·출전시간·역할 중 무엇이 바뀌었는지 적는다. 성공률만 바뀌었으면 use 를 비운다(1/1 복기 1)")
            elif w in teams and fl == "하락세" and st in ("3점", "공격", "야투", "2점"):
                bad.append(f"{nm} '{w} {st} 하락세'를 이유로 셈. use 를 비운다(1/1 복기 1)")
        R = e.get("reasons") or {}
        for k in ("ah", "ou"):
            for n, x in enumerate(R.get(k) or []):
                q = str(x.get("q") or "")
                if re.search(HOT, q):
                    bad.append(f"{nm} {tag[k]} 근거가 선수나 팀이 식었다·뜨겁다는 말이다: {q[:45]} (1/1 복기 1)")
                if re.search(FEW, q):
                    (ask if n else bad).append(f"{nm} {tag[k]} {'근거' if n else '첫 근거'}가 한두 경기나 세 경기 기록이다: {q[:45]} (1/1 복기 4)")
        for s in re.split(r"(?<=다\.)\s", P["ml"]):
            if re.search(HOT, s):
                ask.append(f"{i}: [일반승] 에 식었다·뜨겁다는 말이 있음 — 지워도 이기는 이유가 남는가(1/1 복기 1): {s[:50]}")
        if (e.get("ou") or {}).get("side") == "u" and any(re.search(PACE, str(x.get("q") or "") + str(x.get("k") or "")) for x in R.get("ou") or []):
            st = str(e.get("slow") or "")
            if len(st) < 15 or st not in P["ou"]:
                bad.append(f"{nm} 언더 근거에 속도를 씀. 속도를 지워도 서는 이유(eye.slow)를 [언오버] 문단의 문장 그대로 적는다. 없으면 반대편에서 다시 분석한다(1/1 복기 2)")
            elif re.search(PACE, st):
                bad.append(f"{nm} eye.slow 가 또 속도 이야기다: {st[:40]} (1/1 복기 2)")
        if (e.get("ml") or {}).get("side") == (e.get("ah") or {}).get("side"):
            continue  # 승과 핸디를 다른 팀으로 고른 경기에서만 같은 선수를 다르게 말하기 쉽다
        T = {k: P[k] + " ".join((((M.get("combo") or {}).get("tiers") or {}).get(f"{i}|{k}") or {}).get("say") or []) for k in ("ml", "ah")}
        LU = e.get("lineup") or {}
        for w in {str(x).split()[-1] for z in "ah" for x in LU.get(z) or []}:
            on = [k for k in T if len(w) > 1 and w in T[k]]
            if len(on) > 1 and len(str((e.get("same") or {}).get(w) or "")) < 20:
                bad.append(f"{nm} 승과 핸디를 다른 팀으로 골랐는데 '{w}' 선수가 두 이유에 다 나옴. 서로 어긋나지 않는지 eye.same['{w}'] 에 한 문장으로 적는다(1/1 복기 3)")


def check_guard():
    """공을 모는 선수와 에이스를 막던 수비수 (원문 34)"""
    import guard

    for g in S["nba"]:
        i = g["id"]
        if i in EY and i in GM and not started(g):
            bad.extend(guard.bad(g, EY[i], "\n".join(GM[i])))


CHECKS = [  # (이 날짜 경기부터, 점검)
    ("", check_form),
    ("2026-12-26", check_lineup),
    ("2026-12-27", check_flow_who),
    ("2026-12-29", check_matchup),
    ("2026-12-29", check_pick),
    ("2026-12-29", check_absence),
    ("2026-12-26", check_basis),
    ("2027-01-01", check_scene),
    ("2027-01-01", check_read),
    (NEWFORM, check_headings),
    ("2027-01-01", check_watch),
    ("2027-01-01", check_drop),
    ("2027-01-01", check_trend),
    ("2027-01-01", check_rest),
    ("2027-01-02", check_big),
    ("2027-01-03", check_lesson),
    ("2027-01-03", check_guard),
]
for since, check in CHECKS:
    if D >= since:
        check()
print(f"[오류] {len(bad)}개")
[print(" -", x) for x in bad]
print(f"[확인] {len(ask)}개")
[print(" -", x) for x in ask]
sys.exit(1 if bad else 0)
