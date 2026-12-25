"""เลือก Best Bet จาก record และสัญญาณเสริม (ทดลอง)"""
from .config import (
    AH_HOME_ODDS_MAX, AH_HOME_OVERRIDE_SCORE, AWAY_FORM_EDGE_THRESHOLD, CONCEDED_EDGE_THRESHOLD,
    GATE2_MIN_WINRATE, OU_OVERROUND_EDGE_THRESHOLD, OVERROUND_EDGE_THRESHOLD, SIDES,
)
from .utils import nz


def side_scans(p):
    """ผล gate scanner ทั้ง 4 ฝั่งจาก record: [{side, wr (%), gates, odds, qualified}]"""
    scans = []
    for side in SIDES:
        prefix = side.lower().replace(' ', '_')
        wr = nz(p.get(f'{prefix}_win_rate')) * 100
        gates = int(nz(p.get(f'{prefix}_gates_passed')))
        scans.append({
            'side': side, 'wr': wr, 'gates': gates, 'odds': nz(p.get(f'{prefix}_odds')),
            'qualified': gates >= 4 and wr >= GATE2_MIN_WINRATE * 100,
        })
    return scans


def compute_best_side(p):
    """คำนวณ Best Bet สดจาก gate scanner data (win_rate + gates_passed ของ 4 ฝั่ง)
    แทนการพึ่ง recommended_side ใน DB ที่อาจผิดจากโค้ดเวอร์ชันเก่า (เช่น FLIP bug)
    คืน side name ('AH Home'/'AH Away'/'OU Over'/'OU Under') หรือ None ถ้าไม่มีฝั่งผ่าน

    ⚠️ AH Away ถูกลดความสำคัญ: ข้อมูล 236 เคส (ยืนยัน 4 รอบ) ชี้ว่าทีมเยือนในบอล
    niche เสียเปรียบเชิงโครงสร้าง (AH Away เสมอ ~45% vs AH Home ~55%). Gate ที่เคย
    แนะนำ AH Away ได้ WR แค่ 40% (ฉุด ROI). จึง:
      - ถ้ามีฝั่งอื่น (Home/Over/Under) ที่ qualified → ใช้ฝั่งนั้นแทน AH Away เสมอ
      - ถ้า AH Away เป็นฝั่งเดียวที่ qualified → คืน None (ข้ามคู่นั้น)"""
    qualified = [s for s in side_scans(p) if s['qualified'] and s['side'] != 'AH Away']
    if not qualified:
        return None
    return max(qualified, key=lambda s: s['wr'])['side']


def ah_home_confidence(p):
    """นับสัญญาณสนับสนุน AH Home (0-5) — ยิ่งสูงยิ่งน่าเล่น AH Home
    คืน (score, list ของสัญญาณที่เข้า)
    สัญญาณที่ 5 (odds≤1.90) เพิ่มจากวิเคราะห์ 236 เคส: ทำให้ scoring แม่นขึ้น
    (5 สัญญาณ→75%, เล่นเมื่อ≥4→62% ดีกว่าเกณฑ์เดิม ≥3→57%)"""
    hits = []
    if nz(p.get('ou_overround')) > OU_OVERROUND_EDGE_THRESHOLD:
        hits.append('ค่าน้ำ O/U สูง')
    if nz(p.get('divergence_wl')) > 0:
        hits.append('Stat เชียร์เจ้าบ้าน')
    if nz(p.get('home_wr_5g')) >= 0.40:
        hits.append('เจ้าบ้านฟอร์มดี')
    if nz(p.get('stat_lambda_home')) >= 1.5:
        hits.append('เจ้าบ้านคาดยิงสูง')
    if 0 < nz(p.get('ah_home_odds')) <= AH_HOME_ODDS_MAX:
        hits.append('ตลาดเชียร์เจ้าบ้าน (ราคา≤1.90)')
    return len(hits), hits


def stat_side(p):
    """ฝั่ง AH ที่ Stat เชียร์มากกว่าตลาด"""
    return 'AH Home' if nz(p.get('divergence_wl')) > 0 else 'AH Away'


def is_high_ah_overround(p):
    return nz(p.get('ah_overround')) > OVERROUND_EDGE_THRESHOLD


def is_bad_away_form(p):
    return nz(p.get('away_wr_5g'), 1.0) <= AWAY_FORM_EDGE_THRESHOLD


def is_ah_combo(p):
    """ค่าน้ำ O/U สูง + ทีมเยือนฟอร์มแย่"""
    return nz(p.get('ou_overround')) > OU_OVERROUND_EDGE_THRESHOLD and is_bad_away_form(p)


def is_ou_combo(p):
    """ค่าน้ำ O/U สูง + ทั้งคู่เสียประตูเยอะ (เฉลี่ย 2 ทีม ใน 5 นัด)"""
    conceded = (nz(p.get('home_ga')) + nz(p.get('away_ga'))) / 10
    return nz(p.get('ou_overround')) > OU_OVERROUND_EDGE_THRESHOLD and conceded > CONCEDED_EDGE_THRESHOLD


def compute_edge_signals(p):
    """คืน list ของสัญญาณเสริม — แต่ละตัวเป็น dict
    {label, status: 'strong'/'positive'/'neutral'/'caution', detail}"""
    signals = []

    ah_or = nz(p.get('ah_overround'), None)
    away_wr = nz(p.get('away_wr_5g'), None)

    # 🏠 AH HOME CONFIDENCE — นับสัญญาณสนับสนุนเจ้าบ้าน (home advantage niche)
    ah_score, _ = ah_home_confidence(p)
    if ah_score >= AH_HOME_OVERRIDE_SCORE:
        signals.append({
            'label': f'🏠 AH HOME มั่นใจสูง ({ah_score}/5 สัญญาณ)',
            'status': 'strong',
            'detail': '≥4 สัญญาณหนุนเจ้าบ้าน (อดีต WR ~62-75%) → เล่น AH Home น่าสนใจ'
        })
    elif ah_score == 3:
        signals.append({
            'label': f'🏠 AH Home ค่อนข้างมั่นใจ ({ah_score}/5)',
            'status': 'positive',
            'detail': 'สัญญาณหนุนเจ้าบ้าน 3/5 (อดีต WR ~52-57%)'
        })

    # ⭐ COMBO SIGNAL (แข็งแกร่งสุด) — OU overround สูง + ทีมเยือนฟอร์มแย่
    if is_ah_combo(p):
        signals.append({
            'label': '⭐ AH COMBO: ค่าน้ำ O/U สูง + เยือนฟอร์มแย่',
            'status': 'strong',
            'detail': 'อดีต WR ~61% (เทียบไม่เข้า combo ~45%) → เล่น AH ตาม Stat น่าสนใจ'
        })

    # ⭐ OU OVER COMBO — OU overround สูง + ทั้งคู่เสียประตูเยอะ → เล่น Over
    if is_ou_combo(p):
        signals.append({
            'label': '⭐ OU COMBO: ค่าน้ำ O/U สูง + ทั้งคู่เสียเยอะ',
            'status': 'strong',
            'detail': 'อดีต Over WR ~58% (เทียบ Over ทั่วไป ~50%) → เล่น สูง (Over) น่าสนใจ'
        })

    # สัญญาณเดี่ยว (อ่อนลงแล้ว — แสดงเป็นข้อมูลประกอบ)
    if ah_or is not None:
        if ah_or > OVERROUND_EDGE_THRESHOLD:
            signals.append({
                'label': f'ค่าน้ำ AH สูง ({ah_or:.1f}%)',
                'status': 'neutral',
                'detail': 'เคยเป็นสัญญาณบวก แต่อ่อนลงเมื่อข้อมูลมากขึ้น (เฝ้าดู)'
            })
        else:
            signals.append({
                'label': f'ค่าน้ำ AH ต่ำ ({ah_or:.1f}%)',
                'status': 'caution',
                'detail': 'ตลาด efficient → ระวัง'
            })

    if away_wr is not None:
        if away_wr <= AWAY_FORM_EDGE_THRESHOLD:
            signals.append({
                'label': f'ทีมเยือนฟอร์มแย่ ({away_wr*100:.0f}%)',
                'status': 'positive',
                'detail': 'เจ้าบ้านได้เปรียบ — แข็งขึ้นเมื่อรวมกับค่าน้ำ O/U สูง'
            })
        else:
            signals.append({
                'label': f'ทีมเยือนฟอร์มดี ({away_wr*100:.0f}%)',
                'status': 'neutral',
                'detail': 'คู่สูสี → ระวัง'
            })
    return signals
