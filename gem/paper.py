"""โหมดจดผล (ไม่ลงเงินจริง) — พิสูจน์กฎที่ล็อกไว้ข้อเดียวกับข้อมูลใหม่

record ที่จดผลมี bet_phase = PAPER_PHASE ส่วนราคาปิดเก็บเป็น JSON ในคอลัมน์ notes
จึงไม่ต้องแก้โครงสร้างตาราง
"""
import json
from dataclasses import dataclass
from statistics import mean, stdev

from .config import PAPER_PHASE
from .engine import score_distributions
from .odds import to_decimal
from .settlement import bet_result, has_goals, is_settled, settle_ah_ou
from .utils import nz

TARGET_BILLS = 200
RULE_SIDE = 'AH Home'
RULE_LABEL = 'AH Home เมื่อเข้า ≥4/5 สัญญาณ'
CLOSING_MARGIN_RANGE = (0.98, 1.25)  # 1/ราคาเหย้า + 1/ราคาเยือน ที่ยังสมเหตุสมผล


def matches_rule(p):
    """กฎที่ล็อกไว้ — จงใจเขียนเกณฑ์ซ้ำแทนการอ่าน config

    ห้ามแก้ระหว่างเก็บข้อมูล: ถ้ากฎเปลี่ยนตามผลที่เห็น ข้อมูลที่เก็บมาจะใช้พิสูจน์อะไรไม่ได้
    """
    return sum((
        nz(p.get('ou_overround')) > 104.8,
        nz(p.get('divergence_wl')) > 0,
        nz(p.get('home_wr_5g')) >= 0.40,
        nz(p.get('stat_lambda_home')) >= 1.5,
        0 < nz(p.get('ah_home_odds')) <= 1.90,
    )) >= 4


def is_paper(p):
    return nz(p.get('bet_phase'), None) == PAPER_PHASE


def is_paper_bill(p):
    return is_paper(p) and matches_rule(p)


# ── ราคาปิด ──
@dataclass(frozen=True)
class Closing:
    line: float       # บวก = เจ้าบ้านต่อ
    home_odds: float  # decimal
    away_odds: float

    @property
    def is_valid(self):
        if min(self.home_odds, self.away_odds) <= 1:
            return False
        low, high = CLOSING_MARGIN_RANGE
        return low <= 1 / self.home_odds + 1 / self.away_odds <= high


def _notes(p):
    raw = nz(p.get('notes'), None)
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        data = None
    return data if isinstance(data, dict) else {'text': str(raw)}


def get_closing(p):
    try:
        c = _notes(p)['closing']
        closing = Closing(float(c['line']), float(c['home']), float(c['away']))
    except (KeyError, TypeError, ValueError):
        return None
    return closing if closing.is_valid else None


def make_closing(line, home_odds, away_odds):
    """รับราคาแบบ 0.xx หรือ decimal"""
    return Closing(float(line), to_decimal(home_odds), to_decimal(away_odds))


def closing_updates(p, closing):
    """field ที่ต้องอัปเดตเมื่อบันทึกราคาปิด (เก็บข้อความอื่นใน notes ไว้)"""
    data = {**_notes(p), 'closing': {
        'line': closing.line, 'home': closing.home_odds, 'away': closing.away_odds}}
    return {'notes': json.dumps(data, ensure_ascii=False)}


def _home_ev(margins, line, odds):
    """กำไรคาดหวังต่อเงิน 1 หน่วยของ AH Home"""
    ev = 0.0
    for margin, prob in margins.items():
        win, loss = settle_ah_ou('AH Home', line, None, max(margin, 0), max(-margin, 0))
        ev += prob * (win * (odds - 1) - loss)
    return ev


def closing_value(p):
    """กำไรคาดหวังของราคาที่ได้ เมื่อถือว่าราคาปิด (ถอดค่าน้ำแล้ว) คือความจริง

    > 0 = ได้ราคาดีกว่าตลาดตอนปิดจริงๆ; None ถ้ายังไม่มีราคาปิด
    เส้นขยับได้: หาโมเดลสกอร์ที่ทำให้ราคาปิดยุติธรรมพอดี แล้วใช้ประเมินเส้นที่เราได้
    """
    closing = get_closing(p)
    if closing is None:
        return None
    fair_odds = 1 + closing.home_odds / closing.away_odds  # = 1 / P(เหย้า) หลังถอดค่าน้ำ
    total = (nz(p.get('math_lambda_home')) + nz(p.get('math_lambda_away'))) or 2.6
    low, high = 0.01, 0.99  # สัดส่วนประตูของเจ้าบ้าน
    for _ in range(40):
        share = (low + high) / 2
        margins, _totals = score_distributions(total * share, total * (1 - share), 0.0)
        if _home_ev(margins, closing.line, fair_odds) < 0:
            low = share
        else:
            high = share
    return _home_ev(margins, nz(p.get('ah_line')), nz(p.get('ah_home_odds')))


# ── สรุปผล ──
@dataclass(frozen=True)
class Estimate:
    n: int
    mean: float
    low: float   # ช่วงความเชื่อมั่น 95%
    high: float


def estimate(values):
    if not values:
        return None
    m = mean(values)
    half = 1.96 * stdev(values) / len(values) ** 0.5 if len(values) > 1 else float('inf')
    return Estimate(len(values), m, m - half, m + half)


@dataclass(frozen=True)
class Report:
    bills: list            # ทุกบิลที่เข้ากฎ (รวมที่รอผล)
    complete: int          # มีทั้งผลและราคาปิด
    roi: Estimate | None
    clv: Estimate | None
    outcomes: tuple        # (ชนะ, แพ้, คืนทุน)

    @property
    def status(self):
        """'collecting' | 'passed' | 'failed' — ไม่ตัดสินก่อนครบเป้า กันการหยุดตอนที่ตัวเลขสวย"""
        if self.complete < TARGET_BILLS:
            return 'collecting'
        return 'passed' if self.clv.low > 0 and self.roi.mean > 0 else 'failed'


def unit_return(p):
    """กำไรต่อเงิน 1 หน่วย — None ถ้ายังไม่มีผล"""
    if not (is_settled(p) and has_goals(p)):
        return None
    return bet_result({**p, 'recommended_bet_size': 1}, RULE_SIDE)[0]


def build_report(records):
    bills = [p for p in records if is_paper_bill(p)]
    returns = [unit_return(p) for p in bills]
    values = [closing_value(p) for p in bills]
    done = [r for r in returns if r is not None]
    return Report(
        bills=bills,
        complete=sum(r is not None and v is not None for r, v in zip(returns, values)),
        roi=estimate(done),
        clv=estimate([v for v in values if v is not None]),
        outcomes=(sum(r > 0 for r in done), sum(r < 0 for r in done), sum(r == 0 for r in done)),
    )
