"""Gate 1-4 (บังคับผ่าน) + ขนาดเงินเดิมพัน"""
from .config import (
    GATE1_MAX_OVERROUND, GATE2_MIN_WINRATE, GATE4_MAX_DIVERGENCE, ODDS_MAX, ODDS_MIN, PAPER_PHASE,
)


def check_gate1_market_quality(ah_overround, ou_overround):
    """Gate 1: ตลาดต้องไม่บางเกินไป"""
    avg_or = (ah_overround + ou_overround) / 2
    passed = avg_or <= GATE1_MAX_OVERROUND
    if avg_or <= 104.0:
        tier = "🟢 Liquid"
    elif avg_or <= GATE1_MAX_OVERROUND:
        tier = "🟡 Normal"
    else:
        tier = "🟠 Thin/Niche"
    return passed, tier, avg_or


def check_gate2_win_probability(win_rate):
    """Gate 2: ต้องมี Win Rate ≥ 55%"""
    passed = win_rate >= GATE2_MIN_WINRATE
    return passed, win_rate


def check_gate3_odds_range(odds):
    """Gate 3: Odds ต้องอยู่ในช่วงที่กำหนด"""
    passed = ODDS_MIN <= odds <= ODDS_MAX
    return passed, odds


def check_gate4_math_market_agreement(p_cover_math, p_cover_market):
    """Gate 4: Math กับ Market ต้องไม่ขัดแย้งกันเกินไป"""
    divergence = abs(p_cover_math - p_cover_market)
    passed = divergence <= GATE4_MAX_DIVERGENCE
    return passed, divergence


def run_all_gates(win_rate, odds, ah_overround, ou_overround,
                   p_cover_math, p_cover_market):
    """
    รัน gate ทั้ง 4 (บังคับ) แล้วคืนผลรวม
    Returns: dict พร้อม per-gate result + overall pass/fail
    """
    g1_pass, g1_tier, g1_val = check_gate1_market_quality(ah_overround, ou_overround)
    g2_pass, g2_val = check_gate2_win_probability(win_rate)
    g3_pass, g3_val = check_gate3_odds_range(odds)
    g4_pass, g4_val = check_gate4_math_market_agreement(p_cover_math, p_cover_market)

    all_pass = g1_pass and g2_pass and g3_pass and g4_pass

    return {
        'gate1': {'pass': g1_pass, 'label': 'Market Quality', 'value': g1_val, 'detail': g1_tier},
        'gate2': {'pass': g2_pass, 'label': 'Win Probability', 'value': g2_val, 'detail': f"{g2_val*100:.1f}% (need ≥{GATE2_MIN_WINRATE*100:.0f}%)"},
        'gate3': {'pass': g3_pass, 'label': 'Odds Range', 'value': g3_val, 'detail': f"{g3_val:.2f} (need {ODDS_MIN}-{ODDS_MAX})"},
        'gate4': {'pass': g4_pass, 'label': 'Math-Market Agreement', 'value': g4_val, 'detail': f"Δ{g4_val*100:.1f}% (max {GATE4_MAX_DIVERGENCE*100:.0f}%)"},
        'all_pass': all_pass,
        'gates_passed': sum([g1_pass, g2_pass, g3_pass, g4_pass]),
    }


def get_bet_tier(win_rate):
    """กำหนด tier ตาม win_rate สำหรับ Phase 2 (Dynamic sizing)"""
    if win_rate >= 0.62:
        return "Strong", 0.05
    elif win_rate >= 0.58:
        return "Medium", 0.03
    else:
        return "Weak", 0.02


def calc_bet_size(bankroll, win_rate, phase=1):
    """
    คำนวณขนาดเงินเดิมพัน
    Phase 0: จดผลอย่างเดียว ไม่ลงเงิน
    Phase 1: Fixed 2% เสมอ (calibration — ไม้ที่ 1-50)
    Phase 2: Dynamic ตาม tier (หลัง 50 ไม้ ถ้า WR≥53%)
    """
    if phase == PAPER_PHASE:
        return 0.0, "จดผล", 0.0
    if phase == 1:
        return bankroll * 0.02, "Fixed", 0.02
    else:
        tier, pct = get_bet_tier(win_rate)
        return bankroll * pct, tier, pct
