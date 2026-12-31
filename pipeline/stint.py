"""복기용: 교체 기록으로 '누가 쉴 때·벤치가 나올 때 실제로 어떻게 됐나'를 다시 계산한다. python3 pipeline/stint.py YYYY-MM-DD [경기id ...]
끝난 경기에만 쓴다. 과거 숫자로 다음 경기를 맞히지는 못한다(2027-01-01 시험: 에이스 쉴 때 338/644, 벤치 구간 335/654). 픽 근거로 쓰지 않는다."""
import json, os, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={}"


def sec(p, c):
    s = float(c.split(":")[0]) * 60 + float(c.split(":")[1]) if ":" in c else float(c)
    return (p - 1) * 720 + 720 - s if p <= 4 else 2880 + (p - 5) * 300 + 300 - s


def stints(d):
    """[(쿼터, 시작초, 끝초, 원정 득점, 홈 득점, {팀id: 코트 위 선수id들})], 팀, 홈팀 id. 공식 출전시간과 평균 0.3분 차이."""
    T = {}
    for t in d["boxscore"]["players"]:
        s = t["statistics"][0]
        T[t["team"]["id"]] = {"ab": t["team"]["abbreviation"], "p": {a["athlete"]["id"]: dict(zip(s["names"], a["stats"]), n=a["athlete"]["displayName"], st=a.get("starter")) for a in s["athletes"] if a.get("stats")}}
    tm = {p: t for t in T for p in T[t]["p"]}
    home = next(c["team"]["id"] for c in d["header"]["competitions"][0]["competitors"] if c["homeAway"] == "home")
    P = [(x["period"]["number"], sec(x["period"]["number"], x["clock"]["displayValue"]), x["awayScore"], x["homeScore"], x["type"]["text"], x.get("text", ""), [q["athlete"]["id"] for q in x.get("participants") or []]) for x in d["plays"]]
    out, last = [], (0, 0)
    end = {t: {p for p, v in T[t]["p"].items() if v["st"]} for t in T}
    for q in sorted({x[0] for x in P}):
        X = [x for x in P if x[0] == q]
        on = {}
        for t in T:
            st, inn = [], set()
            for x in X:   # 쿼터 첫 다섯: 들어온 적 없이 나가거나 기록에 나온 선수
                if "enters the game" in x[5] and len(x[6]) >= 2:
                    a, b = x[6][:2]
                    if tm.get(a) == t:
                        if b not in inn and b not in st: st.append(b)
                        inn.add(a)
                elif "Technical" not in x[4] and "Ejected" not in x[4]:
                    st += [a for a in dict.fromkeys(x[6][:3]) if tm.get(a) == t and a not in inn and a not in st]
            if q == 1: st = list(end[t])
            st += [a for a in end[t] if a not in st and a not in inn]
            on[t] = set(st[:5])
        t0, s0, cur = sec(q, "12:00" if q <= 4 else "5:00"), last, last
        for x in X + [None]:
            sub = x and "enters the game" in x[5] and len(x[6]) >= 2
            if x is None or sub:
                t1 = x[1] if x else sec(q, "0:00")
                if t1 > t0 or cur != s0: out.append((q, t0, t1, cur[0] - s0[0], cur[1] - s0[1], {t: frozenset(on[t]) for t in T}))
                t0, s0 = t1, cur
                if sub and tm.get(x[6][0]): on[tm[x[6][0]]].discard(x[6][1]); on[tm[x[6][0]]].add(x[6][0])
            else: cur = (x[2], x[3])
        last, end = cur, {t: set(on[t]) for t in T}
    return out, T, home


def main():
    D, only = sys.argv[1], sys.argv[2:]
    for g in json.load(open(f"{ROOT}/site/data/{D}.json", encoding="utf-8"))["nba"]:
        if only and g["id"] not in only: continue
        d = json.load(urllib.request.urlopen(URL.format(g["eid"]), timeout=30))
        if d["header"]["competitions"][0]["status"]["type"].get("state") != "post": print(f"== {g['id']}: 아직 안 끝남"); continue
        S, T, h = stints(d)
        print(f"== {g['id']} {g['a']['n']} @ {g['h']['n']} (득실은 그 팀 기준)")
        for t in sorted(T, key=lambda t: t == h):
            m = lambda x: x[4] - x[3] if t == h else x[3] - x[4]
            f = lambda sel: "%.0f분 %+d" % (sum(x[2] - x[1] for x in S if sel(x[5][t])) / 60, sum(m(x) for x in S if sel(x[5][t])))
            V = T[t]["p"]; L = [p for p in sorted(V, key=lambda p: -int(V[p]["MIN"]) if V[p]["MIN"].isdigit() else 0) if V[p]["MIN"].isdigit() and int(V[p]["MIN"]) >= 20]
            print(f" {g['h' if t == h else 'a']['n']} | 선발 셋 이상 {f(lambda o: sum(bool(V[p]['st']) for p in o if p in V) >= 3)} | 벤치 셋 이상 {f(lambda o: sum(bool(V[p]['st']) for p in o if p in V) <= 2)}")
            print("   " + " / ".join(f"{V[p]['n']} 뛸 때 {f(lambda o, p=p: p in o)}, 쉴 때 {f(lambda o, p=p: p not in o)}" for p in L))


if __name__ == "__main__": main()
