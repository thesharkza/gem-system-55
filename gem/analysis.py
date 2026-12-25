"""วิเคราะห์ 1 คู่ตั้งแต่ราคาดิบจนถึงคำแนะนำ — ไม่มีโค้ด UI/DB"""
import json
from dataclasses import dataclass, field

from .config import (
    AH_HOME_OVERRIDE_SCORE, EXCLUDED_SIDES, EXTREME_DIVERGENCE_THRESHOLD, GATE5_MODE_FLIP,
    GATE5_MODE_REDUCE, GATE5_MODE_SKIP, MODERATE_DIVERGENCE_THRESHOLD, SIDES,
)
from .engine import (
    ScoreModel, build_score_model, cover_probabilities, effective_win_rate,
    reverse_engineer_lambda,
)
from .gate5 import evaluate_gate5, gate5_confidence_adjustment
from .gates import calc_bet_size, run_all_gates
from .odds import devig_2way, overround, shin_devig, to_decimal
from .signals import ah_home_confidence

THAI_SIDE = {'AH Home': 'เจ้าบ้าน', 'AH Away': 'ทีมเยือน', 'OU Over': 'สูง', 'OU Under': 'ต่ำ'}


@dataclass(frozen=True)
class TeamForm:
    """สถิติ 5 นัดหลังสุด"""
    w: int
    d: int
    l: int
    gf: int
    ga: int
    rank: str = "-"

    @property
    def games(self):
        return self.w + self.d + self.l


@dataclass(frozen=True)
class MatchInput:
    home_team: str
    away_team: str
    league: str
    h1x2: float
    d1x2: float
    a1x2: float
    ah_line: float
    ah_home_odds: float   # รับได้ทั้ง malay (0.xx) และ decimal
    ah_away_odds: float
    ou_line: float
    ou_over_odds: float
    ou_under_odds: float
    home: TeamForm
    away: TeamForm
    temp: float = 25

    @property
    def has_odds(self):
        return (min(self.h1x2, self.d1x2, self.a1x2) > 1.0
                and min(self.ah_home_odds, self.ah_away_odds,
                        self.ou_over_odds, self.ou_under_odds) > 0)

    @property
    def has_stats(self):
        return self.home.games == 5 and self.away.games == 5


@dataclass(frozen=True)
class SideScan:
    name: str
    line_display: str
    odds: float
    win_rate: float
    gates: dict

    @property
    def thai(self):
        return THAI_SIDE[self.name]

    @property
    def is_home(self):
        """True/False สำหรับ AH, None สำหรับ O/U (Gate 5 ไม่มีผลกับ O/U)"""
        return {'AH Home': True, 'AH Away': False}.get(self.name)


@dataclass(frozen=True)
class Analysis:
    match: MatchInput
    market_1x2: tuple           # (home, draw, away) หลังถอดค่าน้ำ
    odds: dict                  # {side: decimal odds}
    ah_overround: float
    ou_overround: float
    model: ScoreModel
    fit_loss: float | None      # None = ไม่ได้ใช้ Auto-Fit
    fit_converged: bool | None
    gate5: dict
    sides: list = field(default_factory=list)

    @property
    def valid_sides(self):
        return [s for s in self.sides if s.gates['all_pass']]

    @property
    def playable_sides(self):
        """ฝั่งที่ผ่าน Gate 1-4 และไม่อยู่ใน EXCLUDED_SIDES"""
        return [s for s in self.valid_sides if s.name not in EXCLUDED_SIDES]


@dataclass(frozen=True)
class Decision:
    """ผลตัดสินใจสุดท้าย

    status: 'signal' | 'no_signal' | 'excluded_side' | 'gate5_skip' | 'gate5_flip_skip'
    """
    status: str
    best: SideScan | None = None        # ฝั่งที่ลง (เฉพาะ status='signal')
    candidate: SideScan | None = None   # ฝั่งที่ผ่าน gate ก่อนเจอ Gate 5
    flipped: bool = False
    override_score: int | None = None   # มีค่าเมื่อ AH Home confidence ชนะ Gate 5
    zone: str = ""
    bet_size: float = 0
    tier_label: str = ""
    tier_pct: float = 0
    multiplier: float = 1.0
    confidence_label: str = ""
    confidence_color: str = ""


def _line_display(side, ah_line, ou_line):
    if side.startswith('OU'):
        return f"{ou_line}"
    if ah_line == 0:
        return "0"
    gives = ah_line > 0 if side == 'AH Home' else ah_line < 0
    return f"{'-' if gives else '+'}{abs(ah_line)}"


def analyze(m: MatchInput, auto_fit=True) -> Analysis:
    market = shin_devig(m.h1x2, m.d1x2, m.a1x2)
    odds = dict(zip(SIDES, map(to_decimal, (
        m.ah_home_odds, m.ah_away_odds, m.ou_over_odds, m.ou_under_odds))))
    fair = dict(zip(SIDES, devig_2way(odds['AH Home'], odds['AH Away'])
                    + devig_2way(odds['OU Over'], odds['OU Under'])))
    ah_or = overround(odds['AH Home'], odds['AH Away'])
    ou_or = overround(odds['OU Over'], odds['OU Under'])

    lambdas = fit_loss = converged = None
    if auto_fit:
        lh, la, fit_loss, converged = reverse_engineer_lambda(
            *market, fair['OU Over'], fair['OU Under'], m.ou_line)
        lambdas = (lh, la)
    model = build_score_model(*market, m.ou_line, odds['OU Over'], odds['OU Under'], lambdas)

    sides = []
    for name in SIDES:
        cover = cover_probabilities(model, name, m.ah_line, m.ou_line)
        win_rate = effective_win_rate(*cover)
        sides.append(SideScan(
            name=name, odds=odds[name], win_rate=win_rate,
            line_display=_line_display(name, m.ah_line, m.ou_line),
            gates=run_all_gates(win_rate, odds[name], ah_or, ou_or,
                                cover[0] + cover[1] * 0.5, fair[name]),
        ))

    h, a = m.home, m.away
    gate5 = evaluate_gate5(
        m.league, h.rank, a.rank,
        h.w, h.d, h.l, h.gf, h.ga, a.w, a.d, a.l, a.gf, a.ga,
        market_p_home=market[0], ou_line=m.ou_line,
        home_team=m.home_team, away_team=m.away_team)
    return Analysis(m, market, odds, ah_or, ou_or, model, fit_loss, converged, gate5, sides)


def decide(a: Analysis, bankroll, phase=1, mode=GATE5_MODE_SKIP) -> Decision:
    """เลือกฝั่งที่จะลง + ขนาดเงิน โดยใช้ Gate 1-4 แล้วตามด้วยโหมด Gate 5"""
    if not a.valid_sides:
        return Decision('no_signal')
    if not a.playable_sides:
        return Decision('excluded_side', candidate=a.valid_sides[0])
    best = candidate = max(a.playable_sides, key=lambda s: s.win_rate)

    div = a.gate5['divergence_wl']
    in_moderate = MODERATE_DIVERGENCE_THRESHOLD <= abs(div) < EXTREME_DIVERGENCE_THRESHOLD
    in_extreme = abs(div) >= EXTREME_DIVERGENCE_THRESHOLD
    follows_stat = (div > 0) == best.is_home
    risky = (in_moderate or in_extreme) and follows_stat
    zone = "Moderate (15-40%)" if in_moderate else "Extreme (≥40%)"

    score = 0
    if best.name == 'AH Home':
        score, _ = ah_home_confidence({
            'ou_overround': a.ou_overround, 'divergence_wl': div,
            'home_wr_5g': a.gate5['home_wr_5g'], 'stat_lambda_home': a.gate5['stat_lh'],
            'ah_home_odds': best.odds,
        })
    override = score >= AH_HOME_OVERRIDE_SCORE

    flipped = False
    if risky and not override:
        if mode == GATE5_MODE_SKIP:
            return Decision('gate5_skip', candidate=candidate, zone=zone)
        if mode == GATE5_MODE_FLIP and in_moderate:
            # พลิกได้เฉพาะเมื่อฝั่งตรงข้ามผ่าน Gate 1-4 ครบ
            opposite = [s for s in a.playable_sides
                        if s.name != best.name and s.name[:2] == best.name[:2]]
            if not opposite:
                return Decision('gate5_flip_skip', candidate=candidate, zone=zone)
            best, flipped = opposite[0], True

    label, color, multiplier = gate5_confidence_adjustment(a.gate5, best.is_home)
    if override:
        label, multiplier = "🏠 AH Home confidence สูง — เล่นเต็ม", 1.0
    elif mode != GATE5_MODE_REDUCE:
        multiplier = 1.0

    size, tier_label, tier_pct = calc_bet_size(bankroll, best.win_rate, phase)
    return Decision(
        'signal', best=best, candidate=candidate, flipped=flipped,
        override_score=score if override and risky else None, zone=zone,
        bet_size=size * multiplier, tier_label=tier_label, tier_pct=tier_pct,
        multiplier=multiplier, confidence_label=label, confidence_color=color)


def to_record(a: Analysis, d: Decision, bankroll, phase):
    """แปลงผลวิเคราะห์เป็นแถวของตาราง gem5_predictions"""
    m, g5 = a.match, a.gate5
    rec = {
        'match_name': f"{m.home_team or 'Home'} vs {m.away_team or 'Away'}",
        'league': m.league, 'league_tier': g5['league_tier'],
        'market_p_home': a.market_1x2[0], 'market_p_draw': a.market_1x2[1],
        'market_p_away': a.market_1x2[2],
        'stat_p_home': g5['stat_p_home'], 'divergence_wl': g5['divergence_wl'],
        'market_total': m.ou_line, 'stat_total': g5['stat_total'],
        'divergence_goals': g5['divergence_goals'],
        'stat_lambda_home': g5['stat_lh'], 'stat_lambda_away': g5['stat_la'],
        'math_lambda_home': a.model.lambda_home, 'math_lambda_away': a.model.lambda_away,
        'auto_fit_used': a.fit_loss is not None,
        'auto_fit_converged': a.fit_converged, 'auto_fit_loss': a.fit_loss,
        'home_rank': m.home.rank, 'away_rank': m.away.rank, 'stadium_temp': m.temp,
        'home_wr_5g': g5['home_wr_5g'], 'away_wr_5g': g5['away_wr_5g'],
        'extreme_wr_flag': g5['extreme_wr_flag'], 'ranking_agrees': g5['ranking_agrees'],
        'ah_line': m.ah_line, 'ou_line': m.ou_line,
        'h1x2_odds': m.h1x2, 'd1x2_odds': m.d1x2, 'a1x2_odds': m.a1x2,
        'ah_overround': a.ah_overround, 'ou_overround': a.ou_overround,
        'gate5_signals': json.dumps(g5['signals'], ensure_ascii=False),
        'gates_passed': max(s.gates['gates_passed'] for s in a.sides),
        'all_gates_pass': bool(a.valid_sides),
        'recommended_side': d.best.name if d.best else None,
        'recommended_bet_size': d.bet_size,
        'bet_phase': phase, 'bankroll_at_time': bankroll,
    }
    for prefix, form in (('home', m.home), ('away', m.away)):
        for key in ('w', 'd', 'l', 'gf', 'ga'):
            rec[f'{prefix}_{key}'] = getattr(form, key)
    # เก็บทั้ง 4 ฝั่ง ไม่ใช่แค่ฝั่งที่แนะนำ เพื่อ backtest ทางเลือกอื่นย้อนหลัง
    for s in a.sides:
        prefix = s.name.lower().replace(' ', '_')
        rec[f'{prefix}_odds'] = s.odds
        rec[f'{prefix}_win_rate'] = s.win_rate
        rec[f'{prefix}_gates_passed'] = s.gates['gates_passed']
    return rec
