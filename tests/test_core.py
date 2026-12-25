"""เทสต์แกนคำนวณ (ไม่ต้องมี DB/Streamlit)"""
import pytest

from gem.analysis import MatchInput, TeamForm, analyze, decide, to_record
from gem.engine import build_score_model, cover_probabilities, effective_win_rate, reverse_engineer_lambda
from gem.gates import calc_bet_size
from gem.odds import devig_2way, parse_line, parse_match_text, shin_devig, to_decimal
from gem.settlement import bet_result, is_settled, result_updates, settle_ah_ou
from gem.signals import bet_side

NAN = float('nan')


# ── ราคา ──
@pytest.mark.parametrize("text,value", [
    ("0.5", 0.5), ("-0.5/1", -0.75), ("+0/0.5", 0.25), ("2.5/3", 2.75), ("0", 0), ("abc", 0),
])
def test_parse_line(text, value):
    assert parse_line(text) == value


def test_parse_match_text():
    parsed = parse_match_text(
        "ทีมเอ VS ทีมบี\nเหย้า 3.48\nเสมอ 4.43\nเยือน 1.64\n"
        "เหย้า 0.99\nAH -0.5/1\nเยือน 0.85\nสูง 0.94\nสูง/ต่ำ 2.5/3\nต่ำ 0.88")
    assert parsed == {
        'home_team': 'ทีมเอ', 'away_team': 'ทีมบี', 'h1x2': 3.48, 'd1x2': 4.43, 'a1x2': 1.64,
        'ah_home_odds': 0.99, 'ah_line_raw': '-0.5/1', 'ah_away_odds': 0.85,
        'ou_over_odds': 0.94, 'ou_line_raw': 2.75, 'ou_under_odds': 0.88,
    }


def test_devig_sums_to_one_and_keeps_order():
    p = shin_devig(1.95, 3.4, 3.9)
    assert sum(p) == pytest.approx(1)
    assert p[0] > p[1] > p[2]
    assert to_decimal(0.95) == 1.95 and to_decimal(1.95) == 1.95


# ── ตัดสินผล ──
@pytest.mark.parametrize("side,ah,ou,score,expected", [
    ('AH Home', 0.5, None, (1, 0), (1, 0)),
    ('AH Home', 0.75, None, (1, 0), (0.5, 0)),
    ('AH Home', 1, None, (1, 0), (0, 0)),
    ('AH Home', 1.25, None, (1, 0), (0, 0.5)),
    ('AH Away', 1.25, None, (1, 0), (0.5, 0)),
    ('AH Away', -0.5, None, (0, 0), (0, 1)),
    ('OU Over', None, 2.25, (1, 1), (0, 0.5)),
    ('OU Under', None, 2.75, (2, 1), (0, 0.5)),
    ('AH Home', NAN, 2.5, (1, 0), (0, 0)),
])
def test_settle(side, ah, ou, score, expected):
    assert settle_ah_ou(side, ah, ou, *score) == expected


def test_is_settled_handles_nan():
    assert is_settled({'actual_result': 'draw'})
    assert not any(is_settled({'actual_result': v}) for v in (None, NAN, '', 'x'))


# ── โมเดล ──
@pytest.fixture(scope="module")
def model():
    return build_score_model(0.85, 0.10, 0.05, 3.5, 1.9, 1.9)


def test_distributions_sum_to_one(model):
    assert sum(model.margins.values()) == pytest.approx(1)
    assert sum(model.totals.values()) == pytest.approx(1)


@pytest.mark.parametrize("line", [x / 4 for x in range(-20, 21)])
def test_cover_mirrors_and_sums_to_one(model, line):
    home = cover_probabilities(model, 'AH Home', line, 2.5)
    away = cover_probabilities(model, 'AH Away', line, 2.5)
    assert sum(home) == pytest.approx(1)
    assert home == away[::-1]


def test_big_handicap_is_not_zero(model):
    """บั๊กเดิม: เส้นตั้งแต่ 2.75 ขึ้นไปได้โอกาส 0% เสมอ เพราะรวมชนะ 3+ ลูกเป็นก้อนเดียว"""
    rates = [effective_win_rate(*cover_probabilities(model, 'AH Home', h, 2.5))
             for h in (2.5, 2.75, 3.5, 4.5)]
    assert all(r > 0.05 for r in rates)
    assert rates[0] > rates[2] > rates[3]


def test_auto_fit_matches_market():
    p = shin_devig(2.05, 3.4, 3.6)
    lh, la, loss, converged = reverse_engineer_lambda(*p, *devig_2way(1.9, 1.94), 2.5)
    assert converged and loss < 1e-3 and lh > la


# ── ตัดสินใจ ──
def make_match(home, away, **kw):
    base = dict(home_team="A", away_team="B", league="X", h1x2=2.28, d1x2=3.8, a1x2=2.87,
                ah_line=0, ah_home_odds=.95, ah_away_odds=.88,
                ou_line=2.25, ou_over_odds=.95, ou_under_odds=.95,
                home=TeamForm(*home, "5"), away=TeamForm(*away, "6"))
    return MatchInput(**{**base, **kw})


MODERATE = make_match((3, 1, 1, 9, 4), (2, 1, 2, 4, 8))
EXTREME = make_match((5, 0, 0, 9, 1), (0, 1, 4, 4, 8))


@pytest.mark.parametrize("match,mode,status,side,size", [
    (MODERATE, 'skip', 'gate5_skip', None, 0),
    (MODERATE, 'reduce', 'signal', 'AH Home', 600),
    (MODERATE, 'flip', 'gate5_flip_skip', None, 0),
    (EXTREME, 'skip', 'gate5_skip', None, 0),
    (EXTREME, 'reduce', 'signal', 'AH Home', 420),
    (EXTREME, 'flip', 'signal', 'AH Home', 600),
])
def test_gate5_modes(match, mode, status, side, size):
    d = decide(analyze(match), bankroll=30000, mode=mode)
    assert d.status == status
    assert (d.best.name if d.best else None) == side
    assert d.bet_size == pytest.approx(size)


def test_ah_home_confidence_overrides_gate5():
    m = make_match((3, 1, 1, 9, 4), (2, 0, 3, 4, 8), ah_home_odds=.87, ah_away_odds=.96,
                   ou_over_odds=.90, ou_under_odds=.90)
    d = decide(analyze(m), bankroll=30000, mode='skip')
    assert (d.status, d.best.name, d.override_score, d.bet_size) == ('signal', 'AH Home', 5, 600)


def test_away_is_never_recommended():
    away_only = make_match((1, 1, 3, 4, 8), (3, 1, 1, 8, 4), h1x2=2.8, d1x2=3.66, a1x2=2.38,
                           ah_home_odds=.77, ah_away_odds=1.08, ou_over_odds=.8, ou_under_odds=1.0)
    a = analyze(away_only)
    assert [s.name for s in a.valid_sides] == ['AH Away']
    for mode in ('skip', 'reduce', 'flip'):
        d = decide(a, 30000, mode=mode)
        rec = to_record(a, d, 30000, 1)
        assert d.status == 'excluded_side'
        assert rec['recommended_side'] is None and rec['recommended_bet_size'] == 0


def test_other_side_is_used_instead_of_away():
    # AH Away มี win rate สูงสุด แต่ต้องเลือก O/U ที่ผ่าน Gate แทน
    m = make_match((2, 2, 1, 6, 5), (2, 1, 2, 5, 5), h1x2=2.5, d1x2=3.33, a1x2=2.85, ah_line=.5,
                   ah_home_odds=.94, ah_away_odds=.89, ou_line=2, ou_over_odds=.8, ou_under_odds=1.04)
    a = analyze(m)
    assert max(a.valid_sides, key=lambda s: s.win_rate).name == 'AH Away'
    assert decide(a, 30000).best.name == 'OU Over'


def test_no_signal_record():
    m = make_match((3, 1, 1, 8, 4), (1, 1, 3, 4, 8), ah_line=.5, h1x2=1.95, d1x2=3.4, a1x2=3.9)
    a = analyze(m)
    d = decide(a, 30000)
    rec = to_record(a, d, 30000, 1)
    assert d.status == 'no_signal'
    assert rec['recommended_side'] is None and rec['recommended_bet_size'] == 0
    assert rec['ah_home_win_rate'] + rec['ah_away_win_rate'] == pytest.approx(1)


def test_bet_size():
    assert calc_bet_size(30000, 0.7, phase=1)[0] == 600
    assert [calc_bet_size(10000, wr, phase=2)[0] for wr in (.55, .58, .62)] == [200, 300, 500]


# ── Best Bet / PnL ──
def record(**kw):
    base = {f'{s}_{k}': v for s in ('ah_home', 'ah_away', 'ou_over', 'ou_under')
            for k, v in (('win_rate', .5), ('gates_passed', 3), ('odds', 1.9))}
    return {**base, 'ah_line': 0.25, 'ou_line': 2.5, 'recommended_bet_size': 600, **kw}


def test_bet_side_follows_prematch():
    passed = dict(ah_home_win_rate=.6, ah_home_gates_passed=4, ah_away_win_rate=.57, ah_away_gates_passed=4)
    assert bet_side(record(**passed, recommended_side='AH Away')) == 'AH Away'
    assert bet_side(record(**passed, recommended_side=None)) is None   # Gate 5 สั่งข้าม
    assert bet_side(record(**passed, recommended_side=NAN)) is None
    assert bet_side(record(**passed, recommended_side='OU Over')) is None  # แถวเก่าที่ไม่ผ่าน gate


def test_result_updates_include_pnl():
    p = record(recommended_side='AH Home', ah_home_win_rate=.6, ah_home_gates_passed=4, market_p_home=.5, stat_p_home=.6,
               market_total=2.5, stat_total=3.4)
    u = result_updates(p, 1, 1)
    assert (u['actual_result'], u['actual_score'], u['bet_outcome'], u['pnl']) == ('draw', '1-1', 'half_loss', -300)
    assert bet_result({**p, **result_updates(p, 2, 1)}) == (pytest.approx(540), 'win')
    assert bet_result(record()) == (None, None)
