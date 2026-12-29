"""다시 볼 경기와 고정된 경기를 나눈다(지침 맨 앞 원문 25).
python3 pipeline/recheck.py D                경기마다 상태를 보여준다
python3 pipeline/recheck.py D --lock id ...  아침 7시 확인 때, 선발이 다 정해진 경기를 고정한다(조건이 안 맞으면 거절)
상태: 시작함 / 글 없음 / 지침 어김 / 고정 / 고정 풀림 / 다시 볼 경기 / 다시 쓸 경기 / 깨끗함
지침 어김은 가장 먼저 지침대로 다시 한다(지침 절대 규칙)."""
import json, os, subprocess, sys
from datetime import datetime, timedelta, timezone
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); KST = timezone(timedelta(hours=9)); TM = f"{ROOT}/model/talk_manual.json"
at = lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=KST)
tip = lambda g: datetime.fromisoformat(g["start"].replace("Z", "+00:00")).astimezone(KST)

def five(e): return {n.split("(")[0] for s in "ha" for n in (e.get("lineup") or {}).get(s) or []}
def big(x, L): return (x.get("min") or 0) >= 20 or x["n"] in L   # 평균 20분 이상이거나 오늘 예상 선발
def unclear(g, e):
    """아직 안 정해진 선수. 결장으로 적혀 있어도 기사에 불투명이면 넣고, 기사에 출전 유력이면 뺀다."""
    L = five(e); return [x["n"] for s in "ha" for x in g[s]["inj"] if big(x, L) and (("불투명" in x["st"] and x.get("flag") not in ("기사상 출전 유력", "기사상 결장 확정")) or (x["st"] == "결장" and x.get("flag") in ("기사상 출전 불투명", "기사상 출전 유력")))]
def outs(g, e): L = five(e); return [x["n"] for s in "ha" for x in g[s]["inj"] if big(x, L) and x["st"] in ("결장", "징계")]

def state(g, talk, e, now=None):
    now = now or datetime.now(KST); e = e or {}
    if tip(g) <= now: return "시작함", ""
    if not talk or not e: return "글 없음", "총평을 처음부터 쓴다"
    U, O, lk = unclear(g, e), outs(g, e), e.get("lock")
    if lk:
        why = [f"{n} 새 결장" for n in O if n not in (lk.get("out") or [])] + [f"{n} 출전 불투명" for n in U] + [f"{n} 결장에서 풀림" for n in lk.get("out") or [] if n not in O]
        return ("고정 풀림", ", ".join(why)) if why else ("고정", lk["at"] + " 고정")
    W = {w.get("n"): w.get("as") for w in e.get("who") or [] if isinstance(w, dict)}; news = [f"{n} 결장이 글에 없음" for n in O if n not in W and n not in U]
    news += [f"{n} 결장으로 정해짐(글은 {'출전' if W[n] == 'in' else '결장'} 가정)" for n in O if W.get(n) in ("in", "out") and n not in U]
    done = {w.get("n") for w in e.get("who") or [] if isinstance(w, dict) and w.get("done")}   # 확인을 마친 선수
    listed = {x["n"] for s in "ha" for x in g[s]["inj"]}; news += [f"{n} 명단에서 빠짐, 출전하는지 확인(글은 {'출전' if a == 'in' else '결장'} 가정)" for n, a in W.items() if n not in listed and n not in done]
    if news: return "다시 쓸 경기", ", ".join(news) + (f" / 아직 불투명: {', '.join(U)}" if U else "")
    if U: return "다시 볼 경기", ", ".join(U) + " 출전 불투명"
    return "깨끗함", "" if e.get("fixed") else "불투명한 선수가 없다 — 픽을 확정(fixed)한다"

def cannot(g, talk, e, now=None):
    """고정하면 안 되는 이유. 빈 목록이면 고정해도 된다."""
    now = now or datetime.now(KST); st, why = state(g, talk, e, now); u = (e or {}).get("lineup") or {}; r = []
    if st == "고정 풀림": st, why = state(g, talk, {k: v for k, v in e.items() if k != "lock"}, now)   # 풀린 경기는 글까지 고친 뒤에만 다시 고정
    if st != "깨끗함": r.append(f"{st} {why}")
    if not (e or {}).get("fixed"): r.append("픽이 확정(fixed)되지 않음")
    if now < tip(g).replace(hour=6, minute=30) or now.date() != tip(g).date(): r.append("고정은 경기 날 아침 6시 30분 뒤 확인부터")
    try:
        if not 0 <= (now - at(u["at"])).total_seconds() <= 3600: r.append("로토와이어 선발을 1시간 안에 다시 보지 않음(eye.lineup.at)")
    except Exception: r.append("선발 확인 시각이 없음")
    if any(len(u.get(s) or []) != 5 for s in "ha"): r.append("예상 선발 5명씩이 없음")
    return r

def broken(D):
    """check_talk 의 오류를 경기별로 모은다. 시간이 지나면 저절로 생기는 것(선발 확인 시각, 움직인 라인)은 어긴 것이 아니다."""
    o = subprocess.run([sys.executable, f"{ROOT}/pipeline/check_talk.py", D], capture_output=True, text=True); out = {}
    if "[오류]" not in o.stdout: return {"*": ["점검이 멈춤: " + (o.stderr.strip().splitlines() or ["이유 모름"])[-1]]}
    for l in o.stdout.split("[확인]")[0].splitlines():
        if not l.startswith(" - ") or any(w in l for w in ("선발 확인이", "옛 숫자", "고정이 풀림")): continue
        i = l[3:].replace("근거 점검 ", "").split(":")[0].split()[0]; out.setdefault(i, []).append(l[3:])
    return out

if __name__ == "__main__":
    D = sys.argv[1]; S = json.load(open(f"{ROOT}/site/data/{D}.json")); T = json.load(open(TM)); M = T.get(D) or {}; GM, EY = M.get("games") or {}, M.get("eye") or {}
    if "--lock" in sys.argv:
        ids = sys.argv[sys.argv.index("--lock") + 1:]; n = 0; BR = broken(D)
        for g in S["nba"]:
            if g["id"] not in ids: continue
            r = cannot(g, GM.get(g["id"]), EY.get(g["id"]))
            r += [f"지침 어김 {len(BR[g['id']])}개: {BR[g['id']][0]}"] if BR.get(g["id"]) else []
            if r: print(f"거절 {g['id']}: {' / '.join(r)}"); continue
            EY[g["id"]]["lock"] = {"at": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "out": outs(g, EY[g["id"]])}; n += 1; print(f"고정 {g['id']}")
        if n: json.dump(T, open(TM, "w"), ensure_ascii=False, indent=1)
        sys.exit()
    BR = broken(D) if GM else {}
    if BR.get("*"): print("지침 점검을 못 돌림:", BR["*"][0])
    print(f"데이터 {S.get('updated')} | 지금 {datetime.now(KST):%m-%d %H:%M}")
    for g in sorted(S["nba"], key=lambda g: g["start"]):
        st, why = state(g, GM.get(g["id"]), EY.get(g["id"]))
        if st not in ("시작함", "글 없음") and BR.get(g["id"]): st, why = "지침 어김", f"{len(BR[g['id']])}개 — {BR[g['id']][0][:150]} ({st} {why})"
        print(f"{st:<7} {g['id']} {tip(g):%H:%M} {g['h']['n']}-{g['a']['n']} (시작까지 {(tip(g)-datetime.now(KST)).total_seconds()/60:.0f}분) {why}")
