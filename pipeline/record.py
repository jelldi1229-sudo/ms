"""조합 및 기록 화면 자료: 총평 픽(talk_manual 의 eye)·급과 조합(combo)·채점 결과(eye_log)를 날짜별로 묶어 site/data/record.json 으로 만든다.
grade.py 가 채점 뒤 부른다. 경기 전 픽도 넣는다. w 는 적중 true / 미적중 false / 무효 null, 아직 안 끝난 경기는 fh 가 없다."""
import os, json, urllib.request
from datetime import datetime, timezone
from common import DATA, MODEL, KO, load, save, now_kst

def live_odds(g, k, p):
    """아직 시작 안 한 경기의 핸디·언오버 배당을 ESPN(DraftKings)에서 받는다. (배당, 라인이 픽과 다른가). 못 받으면 None"""
    try:
        if g.get("status") == "final" or datetime.fromisoformat(g["start"].replace("Z", "+00:00")) <= datetime.now(timezone.utc): return None
        if g["eid"] not in _PC: _PC[g["eid"]] = (json.load(urllib.request.urlopen(urllib.request.Request(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g['eid']}", headers={"User-Agent": "Mozilla/5.0"}), timeout=15)).get("pickcenter") or [{}])[0]
        c = _PC[g["eid"]]; a = c.get("overOdds" if p["side"] == "o" else "underOdds") if k == "ou" else (c.get("homeTeamOdds" if p["side"] == "h" else "awayTeamOdds") or {}).get("spreadOdds")
        return (round(1 + (a / 100 if a > 0 else 100 / -a), 2), (c.get("overUnder") != p["tv"]) if k == "ou" else (c.get("spread") != p["hv"])) if a else None
    except Exception as x: print("배당 못 받음", g.get("id"), repr(x)[:80]); return None
_PC = {}

def build():
    old = {(d["d"], g["id"], k): g[k] for d in (load(os.path.join(DATA, "record.json"), {}) or {}).get("days") or [] for g in d["g"] for k in ("ah", "ou") if g.get(k)}
    L = load(os.path.join(MODEL, "eye_log.json"), {}) or {}; TM = load(os.path.join(MODEL, "talk_manual.json"), {}) or {}; out = []
    for d in sorted({e["date"] for e in L.values()} | {d for d, m in TM.items() if m.get("eye")}, reverse=True):
        m = TM.get(d) or {}; ey = m.get("eye") or {}; G = []
        nba = {g["id"]: g for g in (load(os.path.join(DATA, d + ".json"), {}) or {}).get("nba") or []}
        for i in sorted(set(ey) | {e["id"] for e in L.values() if e["date"] == d}, key=lambda i: ((nba.get(i) or {}).get("start") or "", list(nba).index(i) if i in nba else 99)):
            e, r, g = ey.get(i) or {}, L.get(f"{d}|{i}"), nba.get(i) or {}
            if r: a, h = r["g"].split("@")
            elif g and g.get("status") != "final": a, h = g["a"]["k"], g["h"]["k"]
            else: continue                       # 끝났는데 아직 채점 전이면 다음 갱신 때 들어간다
            src = r or e; x = dict(id=i, h=h, a=a, hn=KO.get(h, h), an=KO.get(a, a), t=g.get("start"))
            if r: x["fa"], x["fh"] = map(int, r["f"].split("-"))
            elif e.get("fixed") is not True: x["dr"] = 1    # 초안
            for k in ("ml", "ah", "ou"):
                p = src.get(k)
                if p: x[k] = dict(s=p["side"], v=p["odd"] if k == "ml" else p["tv"] if k == "ou" else p["hv"] if p["side"] == "h" else -p["hv"], w=p.get("w") if r else None)
                if p and k == "ml":                      # u = 역배 (핸디 점수를 받는 팀의 승. 핸디가 없으면 배당 2.00 이상)
                    hv = (src.get("ah") or {}).get("hv")
                    if ((hv if p["side"] == "h" else -hv) > 0) if hv else (p.get("odd") or 0) >= 2: x[k]["u"] = 1
                if p and k != "ml":      # 핸디·언오버 배당: 픽 옆에 적은 값 → 전에 받아 둔 같은 픽의 값 → 지금 배당 (mv = 라인이 픽과 달라진 뒤 받은 값)
                    q = e.get(k) or {}; b = old.get((d, i, k)) or {}
                    if q.get("odd") and q.get("ln", q.get("hv", q.get("tv"))) == q.get("hv", q.get("tv")): x[k]["o"] = q["odd"]; m1 = q.get("mv")
                    elif b.get("o") and not b.get("mv") and (b["s"], b["v"]) == (x[k]["s"], x[k]["v"]): x[k]["o"] = b["o"]; m1 = None
                    else:
                        y = live_odds(g, k, p) or ((b["o"], b.get("mv")) if b.get("o") and (b["s"], b["v"]) == (x[k]["s"], x[k]["v"]) else None); m1 = y and y[1]
                        if y: x[k]["o"] = y[0]
                    if m1: x[k]["mv"] = 1
            G.append(x)
        if not G: continue
        o = dict(d=d, g=G); C = m.get("combo")
        if C and (C.get("tiers") or C.get("boxes")):
            o["c"] = dict(tiers={k: {f: v.get(f) for f in ("t", "for", "lose", "over", "ask", "say", "wait", "waited") if v.get(f)} for k, v in (C.get("tiers") or {}).items()}, boxes=[{**b, "main": [k.rstrip("!") for k in b["main"]], "sub": (b.get("sub") or "").rstrip("!") or None, "hold": {k.rstrip("!"): k for k in b["main"] + [b.get("sub") or ""] if k}} if b.get("bought") else b for b in C.get("boxes") or []], small={**C["small"], "legs": [k.rstrip("!") for k in C["small"]["legs"]], "hold": {k.rstrip("!"): k for k in C["small"]["legs"]}} if (C.get("small") or {}).get("bought") else C.get("small"), **{f: C[f] for f in ("bm", "cand", "low", "few", "bought") if C.get(f)}, odds=C.get("odds") or {}, fixed=C.get("fixed") is True, at=C.get("fixed_at"))
        out.append(o)
    save(os.path.join(DATA, "record.json"), dict(updated=now_kst().strftime("%Y-%m-%d %H:%M"), days=out)); return out

if __name__ == "__main__":
    for x in build(): print(x["d"], len(x["g"]), "조합" if x.get("c") else "")
