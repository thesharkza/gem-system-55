"""ตัดสินผลเดิมพันและคำนวณ PnL — แหล่งเดียวของกฎ AH/OU ทั้งระบบ"""
from .signals import compute_best_side
from .utils import is_missing, nz

VALID_RESULTS = ('home_win', 'draw', 'away_win')

ODDS_FIELDS = {
    'AH Home': 'ah_home_odds', 'AH Away': 'ah_away_odds',
    'OU Over': 'ou_over_odds', 'OU Under': 'ou_under_odds',
}

# outcome → (สัดส่วนเงินที่ชนะ, สัดส่วนเงินที่แพ้)
FRACTIONS = {
    'win': (1.0, 0.0), 'half_win': (0.5, 0.0), 'push': (0.0, 0.0),
    'half_loss': (0.0, 0.5), 'loss': (0.0, 1.0),
}


def classify_margin(adj):
    """แปลงแต้มหลังหักเส้นเป็นผลเดิมพัน (ปัดเป็น 0.25)"""
    adj = round(adj * 4) / 4
    if adj >= 0.5:
        return 'win'
    if adj == 0.25:
        return 'half_win'
    if adj == 0:
        return 'push'
    if adj == -0.25:
        return 'half_loss'
    return 'loss'


def settle_ah_ou(side, ah_line, ou_line, home_goals, away_goals):
    """คืน (win_fraction, loss_fraction) — ah_line บวก = เจ้าบ้านต่อ, ลบ = เจ้าบ้านรอง"""
    hg, ag = nz(home_goals), nz(away_goals)
    line = ah_line if side in ('AH Home', 'AH Away') else ou_line
    if side not in ODDS_FIELDS or is_missing(line):
        return FRACTIONS['push']
    adj = {
        'AH Home': (hg - ag) - line,
        'AH Away': (ag - hg) + line,
        'OU Over': (hg + ag) - line,
        'OU Under': line - (hg + ag),
    }[side]
    return FRACTIONS[classify_margin(adj)]


def settle_record(p, side):
    """settle_ah_ou จาก record ใน DB"""
    return settle_ah_ou(side, p.get('ah_line'), p.get('ou_line'),
                        p.get('actual_home_goals'), p.get('actual_away_goals'))


def is_settled(p):
    """มีผลการแข่งขันที่ถูกต้องแล้วหรือยัง (NULL/NaN/ค่าว่าง = ยัง)"""
    return p.get('actual_result') in VALID_RESULTS


def has_goals(p):
    return not (is_missing(p.get('actual_home_goals')) or is_missing(p.get('actual_away_goals')))


def side_odds(p, side):
    return nz(p.get(ODDS_FIELDS.get(side)))


def bet_result(p, side=None):
    """คืน (pnl, outcome) ของบิล — ไม่ระบุ side จะใช้ Best Bet; (None, None) ถ้าไม่มีบิล/ผล"""
    side = side or compute_best_side(p)
    if side is None or not has_goals(p):
        return None, None
    win, loss = settle_record(p, side)
    stake = nz(p.get('recommended_bet_size'))
    pnl = stake * win * (side_odds(p, side) - 1) - stake * loss
    outcome = next(k for k, v in FRACTIONS.items() if v == (win, loss))
    return float(pnl), outcome


def tally(records, side_of):
    """นับ (ชนะ, แพ้, คืนทุน) ของ records โดย side_of(p) บอกฝั่งที่เล่น (None = ข้าม)"""
    w = l = push = 0
    for p in records:
        side = side_of(p)
        if not side:
            continue
        win, loss = settle_record(p, side)
        if win > loss:
            w += 1
        elif loss > win:
            l += 1
        else:
            push += 1
    return w, l, push


def compute_wl_winner(market_p_home, stat_p_home, actual_result):
    """Market หรือ Stat ทาย P(home) ใกล้ผลจริงกว่า (ชนะ=1, เสมอ=0.5, แพ้=0)"""
    target = {'home_win': 1.0, 'away_win': 0.0}.get(actual_result, 0.5)
    return _closer(abs(market_p_home - target), abs(stat_p_home - target), 0.03)


def compute_goals_winner(market_total, stat_total, actual_total_goals):
    """Market หรือ Stat ทายประตูรวมใกล้ผลจริงกว่า"""
    return _closer(abs(market_total - actual_total_goals),
                   abs(stat_total - actual_total_goals), 0.2)


def _closer(market_dist, stat_dist, tolerance):
    if abs(market_dist - stat_dist) < tolerance:
        return 'neutral'
    return 'market' if market_dist < stat_dist else 'stat'


def result_updates(p, home_goals, away_goals):
    """field ทั้งหมดที่ต้องอัปเดตเมื่อกรอกสกอร์ของ prediction"""
    if home_goals > away_goals:
        actual_result = 'home_win'
    elif away_goals > home_goals:
        actual_result = 'away_win'
    else:
        actual_result = 'draw'
    total = home_goals + away_goals
    updates = {
        'actual_result': actual_result,
        'actual_score': f"{home_goals}-{away_goals}",
        'actual_home_goals': home_goals,
        'actual_away_goals': away_goals,
        'actual_total_goals': total,
        'wl_winner': compute_wl_winner(p['market_p_home'], p['stat_p_home'], actual_result),
        'goals_winner': compute_goals_winner(p['market_total'], p['stat_total'], total),
    }
    updates['pnl'], updates['bet_outcome'] = bet_result({**p, **updates})
    return updates


# ล้างผลทั้งหมด (กลับเป็น pending)
CLEARED_RESULT = dict.fromkeys((
    'actual_result', 'actual_score', 'actual_home_goals', 'actual_away_goals',
    'actual_total_goals', 'wl_winner', 'goals_winner', 'pnl', 'bet_outcome',
))
