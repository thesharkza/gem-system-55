"""เทสต์โหมดจดผล"""
import pytest

from gem import paper
from gem.paper import build_report, closing_updates, closing_value, get_closing, make_closing, matches_rule
from gem.signals import ah_home_confidence


def bill(**kw):
    return {'bet_phase': 0, 'ou_overround': 106, 'divergence_wl': .1, 'home_wr_5g': .6,
            'stat_lambda_home': 1.8, 'ah_home_odds': 1.90, 'ah_away_odds': 1.90, 'ah_line': 0.5,
            'math_lambda_home': 1.5, 'math_lambda_away': 1.1, 'notes': None, **kw}


def closed(p, *closing):
    return {**p, **closing_updates(p, make_closing(*closing))}


def settled(p, hg, ag):
    result = 'home_win' if hg > ag else 'away_win' if ag > hg else 'draw'
    return {**p, 'actual_result': result, 'actual_home_goals': hg, 'actual_away_goals': ag}


def test_rule_needs_four_signals_and_matches_current_config():
    weak = dict(divergence_wl=-.1, home_wr_5g=.2)
    cases = [bill(), bill(divergence_wl=-.1), bill(**weak), bill(ah_home_odds=1.91, home_wr_5g=.2)]
    assert [matches_rule(p) for p in cases] == [True, True, False, False]
    assert all(matches_rule(p) == (ah_home_confidence(p)[0] >= 4) for p in cases)


def test_closing_round_trip_keeps_other_notes():
    p = closed(bill(notes='จำไว้'), .75, .92, 1.98)
    c = get_closing(p)
    assert (c.line, c.home_odds, c.away_odds) == (.75, 1.92, 1.98)
    assert 'จำไว้' in p['notes']
    assert get_closing(bill(notes=float('nan'))) is None


@pytest.mark.parametrize("odds", [(0, 0), (1.9, 0), (3, 3), (1.2, 1.2)])
def test_unreasonable_closing_is_invalid(odds):
    assert not make_closing(.5, *odds).is_valid


def test_closing_value_same_line():
    # เส้นครึ่งลูก ราคาปิดเท่ากันสองฝั่ง → P = 50% → 1.90 ขาดทุนเท่าค่าน้ำพอดี
    assert closing_value(closed(bill(), .5, 1.9, 1.9)) == pytest.approx(-.05, abs=1e-6)
    assert closing_value(closed(bill(), .5, 1.7, 2.15)) == pytest.approx(1.9 * 2.15 / 3.85 - 1, abs=1e-6)
    assert closing_value(bill()) is None


def test_closing_value_when_line_moves():
    better = closing_value(closed(bill(), .75, 1.9, 1.9))  # เจ้าบ้านต่อลึกขึ้น = เราได้เส้นดีกว่า
    worse = closing_value(closed(bill(), .25, 1.9, 1.9))
    assert better > 0 > -.05 > worse


def test_closing_value_away_favourite_and_lopsided_line():
    for line in (-1.25, 0, 2):
        assert closing_value(closed(bill(ah_line=line), line, 1.9, 1.9)) == pytest.approx(-.05, abs=.02)


def test_report_counts_only_paper_bills_and_waits_for_target(monkeypatch):
    good = settled(closed(bill(), .5, 1.6, 2.35), 1, 0)
    lost = settled(closed(bill(), .5, 1.62, 2.3), 0, 0)
    others = [settled(bill(bet_phase=1), 1, 0), settled(bill(divergence_wl=-1, home_wr_5g=0), 1, 0)]
    no_close = settled(bill(), 1, 0)
    r = build_report([good, good, lost, no_close, bill(), *others])
    assert (len(r.bills), r.complete, r.outcomes, r.status) == (5, 3, (3, 1, 0), 'collecting')
    assert r.roi.mean == pytest.approx((3 * .9 - 1) / 4)

    monkeypatch.setattr(paper, 'TARGET_BILLS', 3)
    assert build_report([good, good, lost]).status == 'passed'
    assert build_report([lost, lost, good]).status == 'failed'          # ROI ติดลบ
    bad_price = settled(closed(bill(), .5, 1.95, 1.85), 1, 0)
    assert build_report([bad_price] * 3).status == 'failed'             # ชนะแต่ได้ราคาแย่กว่าราคาปิด
    assert build_report([]).status == 'collecting'
