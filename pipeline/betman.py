"""배트맨 배당 추정과 강팀 경기 자료 (2027-01-01 사용자 요청, 지침 10-3과 "강팀 경기 핸디를 보는 순서").
추정: 드래프트킹스 두 쪽 배당을 배트맨 환급률(두 배당 역수의 합 1.1237)에 맞춘다. 실제 21경기 대조에서 정배 승은 대부분 0.05 안쪽이었다.
화면을 사용자에게 받지 않는다. 핸디·언오버 기준점은 배트맨이 1점쯤 다를 수 있다."""
OV = 1.1237
LOW = 1.2    # 이 아래 일반승은 급도 조합도 아니다(승 확실, 배당 낮음)
MID = 1.3    # 1.2배대는 조합에 하나까지
SINCE = "2027-01-02"


def est(a, b):
    """드래프트킹스 두 쪽 배당 → 배트맨 추정 두 쪽 배당"""
    if not a or not b or a <= 1 or b <= 1:
        return None
    s = (1 / a + 1 / b) / OV
    return [max(1.01, round(a * s, 2)), max(1.01, round(b * s, 2))]


def ml(g):
    v = (((g.get("m") or {}).get("lines")) or {}).get("ml")
    return est(*v) if v and len(v) == 2 else None


def big(g):
    """강팀 승의 배트맨 추정 배당이 1.2 아래면 강팀 쪽(h/a), 아니면 None"""
    v = ml(g)
    return None if not v or min(v) >= LOW else "h" if v[0] < v[1] else "a"


def show(g, G):
    """flow.py [33 강팀 경기 핸디]"""
    f = big(g)
    print("\n=== [33 강팀 경기 핸디] 배트맨 추정 승 배당(홈/원정)", ml(g))
    if not f:
        print("  강팀 승이 1.2배 아래가 아니다. eye.big 은 적지 않는다.")
        return
    u = "a" if f == "h" else "h"
    row = lambda t, k: [d["ts"][t].get(k) or 0 for d in G if t in d["teams"]][-10:]
    avg = lambda v: sum(v) / max(1, len(v))
    T = sorted({t for d in G for t in d["teams"]})
    rk = lambda t, k: 1 + sum(avg(row(x, k)) > avg(row(t, k)) for x in T)
    F, U = g[f], g[u]
    print(f"  순서: ① {F['n']}이(가) 상대 결장 말고 스스로 벌릴 힘 ② {U['n']}이(가) 따라붙을 길(3점 시도부터) ③ {F['n']} 벤치가 후반에 지키나 ④ '벌린 적이 드물다'를 지워도 서나")
    print(f"  ② {U['n']} 최근 10경기 3점 시도 {avg(row(U['k'], 'tpa')):.1f}개({rk(U['k'], 'tpa')}위) 성공 {avg(row(U['k'], 'tpm')):.1f}개({rk(U['k'], 'tpm')}위) · 경기마다 {row(U['k'], 'tpa')}")
    print(f"  ③ {F['n']} 최근 10경기 벤치 득점 {avg(row(F['k'], 'bench')):.1f}점({rk(F['k'], 'bench')}위) · 경기마다 {row(F['k'], 'bench')} | {U['n']} 벤치 {avg(row(U['k'], 'bench')):.1f}점({rk(U['k'], 'bench')}위)")
    print("  결장 선수가 뛴 경기가 섞였으면 가려 본다. 이 숫자는 확인 항목이지 픽을 정하는 공식이 아니다. eye.big 에 적는다.")


def big_bad(g, e, para):
    """eye.big 점검. (오류 목록)"""
    import re
    f = big(g)
    if not f:
        return []
    b, o, i = e.get("big") or {}, [], g["id"]
    L = b.get("lean") or {}
    for k, nm, m in (("own", "강팀이 상대 결장 말고 스스로 벌릴 힘", 30), ("chase", "약팀이 따라붙을 길(3점 시도부터)", 30), ("bench", "강팀 벤치가 후반에도 지키나", 25)):
        if len(str(b.get(k) or "")) < m or L.get(k) not in ("h", "a", "="):
            o.append(f"{i}: 강팀 경기인데 eye.big.{k}({nm}) 또는 lean.{k}(h/a/=)가 없음 — flow.py [33]")
    if b.get("chase") and not re.search(r"\d", str(b["chase"])):
        o.append(f"{i}: eye.big.chase 에 3점 시도 수가 없음 — flow.py [33]")
    st = str(b.get("stand") or "")
    if len(st) < 15 or st not in para:
        o.append(f"{i}: eye.big.stand(기록과 상대 결장을 지워도 서는 이유)를 [핸디] 문단의 문장 그대로 적는다. 없으면 반대편에서 다시 분석한다(강팀 경기 핸디를 보는 순서)")
    elif re.search(r"(?:\d+|[한두세네다섯여섯일곱여덟아홉열]+) ?(?:경기|번) (?:중|가운데)|드물|벌린 적|넘긴 적|결장|빠져|빠진|없는 상대", st):
        o.append(f"{i}: eye.big.stand 가 기록이나 결장 이야기다: {st[:40]}")
    return o


def gathered(e):
    """세 확인이 고른 쪽으로 모였나: 반대쪽이 없고 같은 쪽이 둘 이상"""
    L, s = ((e.get("big") or {}).get("lean") or {}), (e.get("ah") or {}).get("side")
    v = [L.get(k) for k in ("own", "chase", "bench")]
    return all(x in (s, "=") for x in v) and v.count(s) >= 2
