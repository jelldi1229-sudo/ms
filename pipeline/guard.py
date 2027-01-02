"""[34 공을 모는 선수와 에이스 수비수] 지침 원문 34. python3 pipeline/guard.py YYYY-MM-DD [경기id ...] (flow.py 도 부른다)
시즌 수비 매치업은 NBA Miner(nbaminer.com/defensive-assignments)에서 읽는다. 지난 경기 기록이라 오늘 누가 누구를 막는지는 예상이다."""
import json, os, re, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SINCE = "2027-01-03"
BASE = "https://nbaminer.com/"


def _get(u):
    return subprocess.run(["curl", "-sfL", "-m", "40", "-H", "User-Agent: Mozilla/5.0", u], capture_output=True).stdout


def load():
    """{영어 이름: {team, poss, top: [(상대, 공격 수, 내준 점수)]}}. 못 읽으면 빈 것"""
    f = os.path.join(tempfile.gettempdir(), "ms_guard.json")
    try:
        if not os.path.exists(f) or time.time() - os.path.getmtime(f) > 6 * 3600:
            m = re.search(rb"_file/data/defensive_assignments\.[0-9a-f]+\.json", _get(BASE + "defensive-assignments"))
            b = _get(BASE + m.group().decode()); json.loads(b); open(f, "wb").write(b)
        d = json.load(open(f, encoding="utf-8")); c, n = d["cols"], d["names"]
        s = max(r[c.index("season")] for r in d["rows"])
        return {n[str(r[0])]: dict(team=r[c.index("team")], poss=r[c.index("poss")], top=[(n.get(str(x[0]), "?"), x[1], x[2]) for x in r[c.index("top")]]) for r in d["rows"] if r[c.index("season")] == s}
    except Exception:
        return {}


def show(g, DA=None):
    DA = load() if DA is None else DA
    KO = json.load(open(f"{ROOT}/model/names_ko.json", encoding="utf-8")); ko = lambda x: KO.get(x, x)
    BY = {ko(k): v for k, v in DA.items()}
    print("\n=== [34 공을 모는 선수와 에이스 수비수] (원문 34. 지난 경기 기록이라 오늘 매치업은 예상)")
    if not DA: print("  !! 수비 매치업 자료를 못 읽음. 아는 척하지 말고 역할과 기사로만 본다")
    for s, o in ("ha", "ah"):
        X, Y = g[s], g[o]; st = {p["n"]: p["st"] for p in X["ply"]}
        st.update({i["n"]: i["st"] for i in X.get("inj") or [] if i.get("rot")})
        H = sorted([p for p in X["ply"] if p.get("min", 0) >= 12], key=lambda p: -p["ast"])[:5]
        print(f"  ■ {X['n']} 공을 모는 선수: " + " · ".join(f"{p['n']} {p['ast']}도움 {p['tov']}실책 공격비중 {p['usg']}%{'(' + p['st'] + ')' if p['st'] else ''}" for p in H))
        print(f"    팀 실책 적은 순 {X['rk'].get('tovp')}위 ↔ {Y['n']} 끌어낸 실책 {Y['rk'].get('ftov')}위")
        L = [(p["n"], BY[p["n"]]) for p in X["ply"] if p["n"] in BY and BY[p["n"]]["top"]]
        for n, v in sorted(L, key=lambda z: -z[1]["poss"])[:11]:
            print(f"    {n}{' [' + st[n] + ']' if st.get(n) else ''} 가장 오래 맡은 상대: " + ", ".join(f"{ko(a)}({b:.0f}번 {c}점)" for a, b, c in v["top"]))
    print("  물음 ① 공을 모는 주된 선수가 빠진 팀이 있나. 대신 모는 선수를 오늘 상대의 누가 압박하나 ② 상대 에이스를 맡던 수비수가 빠진 팀이 있나. 남은 선수 중 누가 맡고, 상대의 누가 편해지나 → 득점과 실점이 각각 어디로 움직이나")


def bad(g, e, body):
    """eye.guard 점검"""
    i, v, o = g["id"], e.get("guard") or {}, []
    for k, nm in (("ball", "공을 모는 선수와 상대 압박"), ("stop", "에이스를 막던 수비수")):
        x = v.get(k) or {}
        if len(str(x.get("see") or "")) < 30: o.append(f"{i}: eye.guard.{k}.see({nm})가 없음 — flow.py [34](지침 원문 34)"); continue
        if x.get("on") and (len(str(x.get("q") or "")) < 15 or x["q"] not in body): o.append(f"{i}: eye.guard.{k} 가 해당(on)인데 q 가 글의 문장과 다름(지침 원문 34)")
    if len(str(v.get("total") or "")) < 30: o.append(f"{i}: eye.guard.total(두 팀 득점이 각각 어디로 움직이고 고른 언오버와 맞나)이 없음(지침 원문 34)")
    if len(str(v.get("weigh") or "")) < 30: o.append(f"{i}: eye.guard.weigh(픽에 준 무게)가 없음(지침 원문 34)")
    return o


if __name__ == "__main__":
    S = json.load(open(f"{ROOT}/site/data/{sys.argv[1]}.json", encoding="utf-8")); DA = load()
    for g in S["nba"]:
        if len(sys.argv) < 3 or g["id"] in sys.argv[2:]: print(f"\n##### {g['id']} {g['h']['n']}(홈)-{g['a']['n']}"); show(g, DA)
