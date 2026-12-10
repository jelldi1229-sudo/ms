"""픽 규칙 (build.py·grade.py 공용)"""

def ah_rule(p, gap):
    """rule "base" (12/10 17시부터): 시뮬 모델 확률 높은 쪽 그대로. 아래 ah_rule_ml4 는 이전 규칙(기록용)."""
    ps = "h" if p > 0.5 else "a" if p < 0.5 else ("h" if gap > 0 else "a")
    return ps, False, "base"

def ah_rule_ml4(p, gap):
    """핸디 픽 (rule "ml4", 12/10부터). p = 홈 커버 확률(보정 전), gap = 모델 마진 − 시장(+면 홈 쪽).
    확률 높은 쪽(ps)과 점수 차이가 가리키는 쪽(gs)이 같으면 '같음', 다르면 '엇갈림'.
      차이 0.0    : 확률 높은 쪽 그대로
      차이 0.1~0.4: 같음 → 반대편 / 엇갈림 → 차이 쪽   (둘 다 = 확률 낮은 쪽)
      차이 0.5~0.9: 같음 → 반대편 / 엇갈림 → 확률 높은 쪽
      차이 1.0 이상: 확률 높은 쪽
    이전: ml3 = 차이 0.9 이하면 확률 낮은 쪽, ml2 = 0.5 미만이면 확률 낮은 쪽."""
    ag = round(abs(gap), 1)
    ps = "h" if p > 0.5 else "a" if p < 0.5 else ("h" if gap > 0 else "a")
    gs = "h" if gap > 0 else "a" if gap < 0 else ps
    other = "a" if ps == "h" else "h"; agree = ps == gs
    if ag == 0: side, why = ps, "zero"   # 12/10 사용자 요청: 차이 0.0이면 확률 높은 쪽 그대로 (백테스트 3/9)
    elif ag <= 0.4: side, why = other, ("small_same" if agree else "small_split")
    elif ag <= 0.9: side, why = (other, "mid_same") if agree else (ps, "mid_split")
    else: side, why = ps, "big"
    return side, side != ps, why
