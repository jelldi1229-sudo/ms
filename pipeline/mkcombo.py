"""급을 준 픽으로 조합 뼈대를 짠다: python3 pipeline/mkcombo.py D [--top id|k,id|k ...]
규칙은 지침 10-3(지금 쓰는 조합 기준) 그대로이고, 마지막 확인은 check_tier.py 의 combos() 로 한다.
급 → 조합 후보(cand) → 차선(남은 참고픽, 서브 자리에만) 차례로 쓴다. 배당은 선을 넘는지만 보고, 높다고 고르지 않는다.
--top: 같은 급 안에서 더 믿는 차례. 없으면 같은 급끼리는 가르지 못하니 '동점'이라고 알린다.
픽과 급은 바꾸지 않고 파일도 고치지 않는다. 고른 이유(why), 차선의 why·risk 는 사람이 읽고 쓴다.
먼저 `python3 pipeline/check_tier.py D --odds` 로 배트맨 추정 배당(combo.bm)을 채운다."""
import itertools as it, json, os, sys
from math import prod
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import betman
import check_tier as CT

W = {1: 100, 2: 60, 3: 36}   # 급 사이의 차례만 정하는 값. 적중 확률이 아니다
CAND, LAST = 20, 6
KEEP = 250   # 점수가 높은 박스 몇 개까지 서로 짝지어 보나


def pool(C, pri, skip=()):
    """쓸 수 있는 픽 {열쇠: (값, 차선인가)} 와 못 쓰는 까닭"""
    T, CD, B, P, no = C.get("tiers") or {}, C.get("cand") or {}, C.get("bm") or {}, {}, {}
    for i, e in CT.EY.items():
        for k in ("ml", "ah", "ou"):
            key = f"{i}|{k}"
            if i not in CT.S or not e.get(k):
                continue
            if i in skip or CT.started(i):
                no[key] = "시작한 경기"; continue
            if not B.get(key):
                no[key] = "배트맨 추정 배당 없음"; continue
            if k == "ml" and B[key] < betman.LOW:
                no[key] = f"배트맨 {B[key]}배, 1.2배 아래"; continue
            if (T.get(key) or {}).get("wait"):
                no[key] = "라인업 대기"; continue
            last = key not in T and not (key in CD and not CD[key].get("last"))
            out = [x for x in CT.facts(key)[0] if "출전 불투명" in x or "확정 전" in x or ("참고용" in x and not last)]
            if out:
                no[key] = ", ".join(out); continue
            v = W[T[key]["t"]] if key in T else LAST if last else CAND
            P[key] = (v + (len(pri) - pri.index(key)) * 0.5 if key in pri else v, last)
    return P, no


def boxes(P, B):
    """규칙에 맞는 메인 박스 전부 (값, 종류, 메인, 서브). 값 = 메인 자리 + 서브 자리의 절반"""
    G = lambda k: k.split("|")[0]
    low = lambda k: k.endswith("|ml") and B[k] < betman.MID
    R = []
    for L in it.combinations(P, 3):
        if len({G(k) for k in L}) < 3 or sum(map(low, L)) > 1:
            continue
        m = prod(B[k] for k in L)
        v = [P[k][0] for k in L]
        if m >= 3.0 and not any(P[k][1] for k in L) and max(v) - min(v) < 10:
            R.append((sum(v) - min(v) * 0.5, "three", L, None))
        for s in L:
            a = tuple(k for k in L if k != s)
            if m >= 3.2 and prod(B[k] for k in a) >= 2.1 and not any(P[k][1] for k in a) and P[s][0] <= min(P[k][0] for k in a):
                R.append((sum(P[k][0] for k in a) + P[s][0] * 0.5, "main", a, s))
    return sorted(R, key=lambda r: (-r[0], r[1] != "main", r[2]))


def solve(C, pri=(), skip=()):
    B = C.get("bm") or {}
    P, no = pool(C, list(pri), skip)
    R = boxes(P, B)
    T, G = C.get("tiers") or {}, lambda k: k.split("|")[0]
    # 승부 조합: 주력급 이상 두 픽, 1.8배 이상
    F = sorted((f for f in it.combinations([k for k in P if (T.get(k) or {}).get("t") in (1, 2)], 2)
                if G(f[0]) != G(f[1]) and prod(B[k] for k in f) >= 1.8 and sum(k.endswith("|ml") and B[k] < betman.MID for k in f) < 2),
               key=lambda f: (-sum(P[k][0] for k in f), f))
    spare = [k for k in P if k.endswith("|ml") and B[k] >= betman.MID and (k in T or not P[k][1])]

    def ok(x, y):
        a, b = set(x[2]) | {x[3]}, set(y[2]) | {y[3]}
        if (a & b) - {None}:
            return False
        left = [k for k in spare if k not in a | b]   # 1.3배 넘는 승이 남았는데 1.2배대 추가주력급을 먼저 쓰지 않는다
        return not (left and any(k and k.endswith("|ml") and B[k] < betman.MID and (T.get(k) or {}).get("t") not in (1, 2) for k in a | b))

    def value(x, y):
        """두 박스의 합. 같은 경기가 두 박스에 겹치면 함께 틀릴 수 있어 조금 깎고, 한쪽으로 몰리면 조금 깎는다"""
        a, b = {G(k) for k in (*x[2], x[3]) if k}, {G(k) for k in (*y[2], y[3]) if k}
        return x[0] + y[0] - 4 * len(a & b) - 0.1 * abs(x[0] - y[0])

    def pairs(f=None):
        if f:
            A, Z = ([r for r in R if f[j] in r[2] and f[1 - j] not in (*r[2], r[3])][:KEEP] for j in (0, 1))
            X = [(value(x, y), x, y) for x in A for y in Z if ok(x, y)]
        else:
            X = [(value(x, y), x, y) for x, y in it.combinations(R[:KEEP * 3], 2) if ok(x, y)]
        return sorted(X, key=lambda z: -z[0])

    return P, no, F, pairs, R


def pack(x, n):
    return {"n": n, "k": x[1], "main": list(x[2]), **({"sub": x[3]} if x[3] else {}), "why": ""}


def main():
    pri = sys.argv[sys.argv.index("--top") + 1].split(",") if "--top" in sys.argv else []
    C = json.loads(json.dumps(CT.M.get("combo") or {}))
    B = C.get("bm") or {}
    have = [b for b in C.get("boxes") or [] if b.get("bought")]
    P, no, F, pairs, R = solve(C, pri)
    T = C.get("tiers") or {}
    nm = lambda k: f"{CT.label(k)} [{'차선' if P[k][1] else CT.NAME[T[k]['t']] if k in T else '후보'} {B[k]}]"
    print("쓸 수 있는 픽:", len(P), "| 못 쓰는 급 픽:", ", ".join(f"{k}({no[k]})" for k in T if k in no) or "없음")
    if have:
        print("얼린 박스", [b["n"] for b in have], "는 그대로 둔다. 아래는 바뀐 것이 있을 때만 '오전 추가 박스'로 쓴다.")
    plans = []
    if F:
        X = pairs(F[0])
        if X:
            plans.append(("승부 조합을 나눠 넣은 안", F[0], X[0]))
    X = pairs()
    if X:
        plans.append(("메인 두 박스만 낸 안", None, X[0]))
        v = [P[k][0] for k in P]
        tie = [z for z in X[1:] if z[0] >= X[0][0] - 0.01]
        if tie:
            print(f"동점 안이 {len(tie)}개 더 있다 — 같은 급끼리는 코드가 못 가른다. --top 으로 더 믿는 픽을 알려 주면 그 픽부터 쓴다.")
    if not plans:
        print("두 박스를 못 만든다. 한 박스만 되는 안:" if R else "규칙에 맞는 박스가 없다 — 후보(cand)를 더하거나 few 에 까닭을 적는다.")
        if R:
            print(json.dumps(pack(R[0], "메인 1"), ensure_ascii=False))
        return
    for t, f, (v, x, y) in plans:
        print(f"\n== {t}")
        bx = ([{"n": "승부 조합", "k": "fight", "main": list(f), "why": ""}] if f else []) + [pack(x, "메인 1"), pack(y, "메인 2")]
        for b in bx:
            L = b["main"] + ([b["sub"]] if b.get("sub") else [])
            print(f"  {b['n']} ({b['k']}) 메인 {prod(B[k] for k in b['main']):.2f}배" + (f", 서브까지 {prod(B[k] for k in L):.2f}배" if b.get("sub") else ""))
            for k in L:
                print("    " + ("서브 " if k == b.get("sub") else "메인 ") + nm(k))
        gx = [k.split("|")[0] for b in bx[-2:] for k in b["main"] + [b.get("sub") or ""] if k]
        dup = sorted({g for g in gx if gx.count(g) > 1})
        if dup:
            print("  두 박스에 겹치는 경기(why 에 적는다):", ", ".join(dup))
        bad, ask = check(C, bx, P)
        print("  규칙 점검:", "통과" if not bad else " / ".join(bad))
        print("  " + json.dumps(bx, ensure_ascii=False))


def check(C, bx, P):
    """check_tier 의 조합 점검을 그대로 돌린다. 사람이 쓸 글 칸(why, 차선의 why·risk)만 채워진 것으로 본다."""
    D2 = json.loads(json.dumps({**C, "boxes": [{**b, "why": "(고른 이유를 사람이 쓴다. 자리 채움 문장)"} for b in bx]}))
    D2.pop("small", None)
    for b in bx:
        k = b.get("sub")
        if k and k in P and P[k][1]:
            D2.setdefault("cand", {})[k] = {"last": True, "why": "자리 채움 문장 " * 6, "risk": "자리 채움 문장 자리 채움 문장"}
    bad, ask = [], []
    CT.combos(D2, D2.get("tiers") or {}, bad, ask)
    return [x for x in bad if "얼리지 않음" not in x], ask


if __name__ == "__main__":
    main()
