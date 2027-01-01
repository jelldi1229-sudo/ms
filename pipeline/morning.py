"""8시 갱신 전에 밤과 지금을 견준다: python3 pipeline/morning.py D [--apply]
한국시간 9시 이후에 시작하는 경기만 본다. 글을 읽지 않고도 어느 경기를 손대야 하는지 알려 준다.
  그대로       선발·결장·라인이 밤과 같다 — 글을 열지 않는다
  숫자만       라인만 움직였다 — 그 문장만 고친다(라인 때문에 픽을 바꾸지 않는다)
  정해짐       불투명하던 선수가 밤 생각대로 정해졌다 — 그 선수 문장만 고치고 확정한다
  아직 불투명  밤 판단 그대로 둔다
  다시 분석    새 결장·복귀, 밤 생각과 반대, 선발 변경, 글 없음 — 지침 전체를 읽고 다시 쓴다
--apply 는 '그대로'인 경기의 선발 확인 시각과 확정 표시만 적는다. 글, 픽, 급, 조합은 건드리지 않는다.
애매하면 '다시 분석' 쪽으로 보낸다. 자료가 낡았으면(60분) 끝 코드 1."""
import json, os, re, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recheck as RC
import rw

KST, tip = RC.KST, RC.tip
ORDER = ["다시 분석", "정해짐", "숫자만", "아직 불투명", "그대로"]


def ko_map(root):
    KO = {rw.nm(k): v for k, v in json.load(open(f"{root}/model/names_ko.json", encoding="utf-8")).items() if isinstance(v, str)}
    return KO


def parts(w):
    """recheck 의 이유를 선수별로 나눈다('명단에서 빠짐, 출전하는지' 안의 쉼표는 그대로)"""
    return [x.strip() for x in re.split(r", (?!출전하는지)", w) if x.strip()]


def classify(g, talk, e, R, KO, now):
    """(분류, 이유 목록, 로토와이어 선발 {a,h} 또는 None)"""
    e = e or {}
    if not talk or not e.get("ah"):
        return "다시 분석", ["글이나 픽이 없음"], None
    ros = {s: {rw.nm(k): v for k, v in (g[s].get("roster") or {}).items()} for s in "ha"}
    ko = lambda s, n: (ros[s].get(rw.nm(n)) or [KO.get(rw.nm(n), n)])[0]
    clean = lambda L: {x.split("(")[0] for x in L or []}
    L, who = e.get("lineup") or {}, {w["n"]: w for w in e.get("who") or [] if isinstance(w, dict) and w.get("n")}
    hold = e.get("hold") or ""
    redo, sure, open_, five = [], [], [], {}

    st, why = RC.state(g, talk, {k: v for k, v in e.items() if k != "lock"}, now)
    if st == "다시 쓸 경기":
        redo += parts(why.split(" / 아직 불투명")[0])
    lk = e.get("lock")
    if lk:
        s2, w2 = RC.state(g, talk, e, now)
        if s2 == "고정 풀림":
            redo += parts(w2)
    U = set(RC.unclear(g, e))

    for s in "ah":
        t = (R.get("teams") or {}).get(g[s]["k"])
        opp = g["a" if s == "h" else "h"]["k"]
        if not t or t.get("opp") not in (None, opp) or len(t.get("starters") or []) != 5:
            redo.append(f"{g[s]['n']} 로토와이어 선발을 못 봄 — 직접 확인")
            continue
        five[s] = [ko(s, p[1]) for p in t["starters"]]
        KO5 = {ko(s, p[1]): KO.get(rw.nm(p[1])) for p in t["starters"]}
        old = clean(L.get(s))
        new = {n for n, alt in KO5.items() if n not in old and alt not in old}
        gone = old - set(five[s]) - {v for v in KO5.values() if v}
        if old and (new or gone):
            quiet = gone and all(who.get(n, {}).get("as") == "out" for n in gone)   # 밤에 이미 빠진다고 보고 쓴 선수의 자리
            (sure if quiet else redo).append(f"{g[s]['n']} 선발 변경: 빠짐 {', '.join(sorted(gone)) or '-'} / 새로 {', '.join(sorted(new)) or '-'}")
        elif not old:
            redo.append(f"{g[s]['n']} 밤에 적어 둔 선발이 없음")
        known = set(RC.outs(g, e)) | {n for n, w in who.items() if w.get("as") != "in"} | {x["n"] for x in g[s]["inj"] if x["st"] in ("결장", "징계") and x["n"] in who}
        tags = {ko(s, n): x for n, x in t.get("mnp") or []}
        for n, x in tags.items():
            r = ros[s].get(next((rw.nm(m) for m, _ in t["mnp"] if ko(s, m) == n), ""))
            core = (r and (r[1] or 0) >= 20) or n in old
            if x in ("Out", "OFS") and core and n not in known:
                redo.append(f"{n} 로토와이어 결장(밤 글은 {'출전 가정' if who.get(n, {}).get('as') == 'in' else '말이 없음'})")
            elif x in ("Ques", "GTD", "Doubt") and core:
                if x == "Doubt" and who.get(n, {}).get("as") == "in":
                    redo.append(f"{n} 출전 어려움으로 바뀜(밤 글은 출전 가정)")
                else:
                    U.add(n)
    listed = {x["n"] for s in "ha" for x in g[s]["inj"]}
    for n, w in who.items():   # 불투명하던 선수의 결말
        if w.get("as") in ("in", "out") and not w.get("done") and n not in U:
            o = n in RC.outs(g, e) or any(x["n"] == n and x["st"] in ("결장", "징계") for s in "ha" for x in g[s]["inj"])
            redo = [x for x in redo if not (x.startswith(f"{n} 결장으로 정해짐") and w["as"] == "out")]   # 밤 생각대로 빠졌다
            if o and w["as"] == "out":
                sure.append(f"{n} 결장으로 정해짐")
            elif not o and w["as"] == "in" and any(n in five.get(s, []) for s in five):
                redo = [x for x in redo if not x.startswith(f"{n} 명단에서 빠짐")]   # 생각대로 뛴다
                if not e.get("fixed"):
                    sure.append(f"{n} 선발로 정해짐")
    redo = [x for x in dict.fromkeys(redo) if not x.startswith("아직 불투명")]

    line = []
    M = (g.get("m") or {}).get("lines") or {}
    for k, f, nm in (("ah", "hv", "핸디"), ("ou", "tv", "총점")):
        a, b = (e.get(k) or {}).get(f), M.get(f)
        if a is not None and b is not None and a != b:
            line.append(f"{nm} {a:g} → {b:g}" + (" (크게 움직임, 원인 확인)" if abs(a - b) >= 2.5 else ""))
    if redo:
        return "다시 분석", redo + [f"{n} 불투명" for n in sorted(U)] + line, five
    if U:
        return "아직 불투명", [f"{n}" + ("" if n in who or n in hold else " (밤 글에 없던 이름 — 확인)") for n in sorted(U)] + line, five
    if sure:
        return "정해짐", sure + line, five
    return ("숫자만", line, five) if line else ("그대로", [], five)


def run(D, S, M, R, KO, now, nine=True):
    out = []
    for g in sorted(S["nba"], key=lambda g: g["start"]):
        if tip(g) <= now or (nine and tip(g).hour < 9 and tip(g).strftime("%Y-%m-%d") == D):
            continue
        out.append((g, *classify(g, (M.get("games") or {}).get(g["id"]), (M.get("eye") or {}).get(g["id"]), R, KO, now)))
    return out


def legs(M):
    C = M.get("combo") or {}
    for b in (C.get("boxes") or []) + ([{"n": "소액 네폴", "main": C["small"].get("legs") or []}] if C.get("small") else []):
        for k in (b.get("main") or []) + ([b["sub"]] if b.get("sub") else []):
            yield b.get("n"), k.rstrip("!")


def main():
    D = sys.argv[1]
    S = json.load(open(f"{RC.ROOT}/site/data/{D}.json", encoding="utf-8")); T = json.load(open(RC.TM, encoding="utf-8")); M = T.get(D) or {}
    R, now = rw.get(), datetime.now(KST)
    stale = rw.age(R) > 60 or (now - RC.at(S["updated"])) > timedelta(minutes=60)
    print(f"지금 {now:%m-%d %H:%M} | 사이트 자료 {S['updated']} | 로토와이어 {R['asof']}" + ("  !! 60분 넘게 지난 자료 — 갱신하고 다시 돌린다" if stale else ""))
    X = run(D, S, M, R, ko_map(RC.ROOT), now)
    if not X:
        print("9시 이후 경기 없음"); return
    for c in ORDER:
        for g, k, why, _ in X:
            if k == c:
                print(f"[{c}] {g['id']} {tip(g):%H:%M} {g['h']['n']}-{g['a']['n']}" + (": " + " / ".join(why) if why else ""))
    bad = {g["id"] for g, k, *_ in X if k == "다시 분석"}
    hit = list(dict.fromkeys(f"{n}의 {k}" for n, k in legs(M) if k.split("|")[0] in bad))
    print("걸린 조합 폴(기존 박스는 고치지 않는다):", ", ".join(hit) or "없음")
    print("결론:", f"다시 쓸 경기 {len(bad)}개" if bad else "다시 쓸 경기 없음 — 지침 전체와 흐름표를 읽지 않아도 된다")
    if "--apply" in sys.argv and not stale:
        n = []
        for g, k, _, five in X:
            e = M["eye"][g["id"]] if k == "그대로" else None
            if e and set(five) == {"a", "h"}:
                e["lineup"] = {**(e.get("lineup") or {}), "src": "로토와이어", "at": R["asof"][:16], "state": "확정" if all("확정" in str(R["teams"][g[s]["k"]]["status"]) for s in "ha") else "예상"}
                if not e.get("fixed"):
                    e.update(fixed=True, fixed_at=f"{now:%Y-%m-%d %H:%M}", hold=None)
                n.append(g["id"])
        if n:
            json.dump(T, open(RC.TM, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("확인 시각·확정 표시를 적은 경기:", ", ".join(n) or "없음")
    sys.exit(1 if stale else 0)


if __name__ == "__main__":
    main()
