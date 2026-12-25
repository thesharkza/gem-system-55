"""Math Engine — Dixon-Coles Poisson, fit λ จากตลาด และโอกาสชนะเดิมพัน (P(cover))"""
import math
from dataclasses import dataclass

from .settlement import classify_margin

MAX_GOALS = 10  # คำนวณสกอร์ 0-9 ต่อทีม


@dataclass(frozen=True)
class ScoreModel:
    lambda_home: float
    lambda_away: float
    margins: dict  # {ประตูเหย้า - ประตูเยือน: prob}
    totals: dict   # {ประตูรวม: prob}


def _poisson_pmf(k, lam):
    if lam <= 0:
        return 0.0 if k > 0 else 1.0
    return (lam**k * math.exp(-lam)) / math.factorial(k)


def score_distributions(lh, la, rho):
    """แจกแจงผลต่างประตูและประตูรวม (Poisson + Dixon-Coles correction)"""
    pmf_h = [_poisson_pmf(i, lh) for i in range(MAX_GOALS)]
    pmf_a = [_poisson_pmf(j, la) for j in range(MAX_GOALS)]
    tau = {
        (0, 0): 1 - lh * la * rho,
        (0, 1): 1 + lh * rho,
        (1, 0): 1 + la * rho,
        (1, 1): 1 - rho,
    }
    margins, totals = {}, {}
    mass = 0.0
    for i in range(MAX_GOALS):
        for j in range(MAX_GOALS):
            p = max(0.0, pmf_h[i] * pmf_a[j] * tau.get((i, j), 1.0))
            mass += p
            margins[i - j] = margins.get(i - j, 0.0) + p
            totals[i + j] = totals.get(i + j, 0.0) + p
    mass = mass or 1e-9
    return ({k: v / mass for k, v in margins.items()},
            {k: v / mass for k, v in totals.items()})


def build_score_model(ph, pd, pa, ou_line, over_odds, under_odds, lambdas=None):
    """สร้างโมเดลสกอร์จากราคาตลาดที่ถอดค่าน้ำแล้ว

    lambdas = (λ_home, λ_away) จาก Auto-Fit; ถ้าไม่ให้มาจะประมาณจากสูตรลัด
    """
    p_over = (1 / over_odds) / (1 / over_odds + 1 / under_odds)
    base_total = ou_line + 0.05 + (p_over - 0.5) * 2.5
    exp_total = max(0.5, base_total + (0.25 - pd) * 4.0)
    if lambdas is None:
        supremacy = (ph - pa) * exp_total ** 0.80
        lh = max(0.15, (exp_total + supremacy) / 2)
        la = max(0.15, (exp_total - supremacy) / 2)
    else:
        lh, la = lambdas
    rho = max(-0.25, min(0.0, -0.15 + (exp_total - 2.5) * 0.05))
    margins, totals = score_distributions(lh, la, rho)
    return ScoreModel(lh, la, margins, totals)


# ── P(cover) ──────────────────────────────────────────────────────────
def _cover(dist, line):
    """(win, half_win, push, half_loss, loss) ของฝั่งที่ชนะเมื่อค่าใน dist มากกว่า line

    ใช้กฎเดียวกับตอนตัดสินผลจริง (settlement.classify_margin) จึงรองรับทุกเส้น
    """
    out = {'win': 0.0, 'half_win': 0.0, 'push': 0.0, 'half_loss': 0.0, 'loss': 0.0}
    for value, p in dist.items():
        out[classify_margin(value - line)] += p
    return tuple(out.values())


def cover_probabilities(model, side, ah_line, ou_line):
    """P(cover) ของ 1 ใน 4 ฝั่ง — ah_line บวก = เจ้าบ้านต่อ, ลบ = ทีมเยือนต่อ"""
    if side in ('AH Home', 'AH Away'):
        result = _cover(model.margins, ah_line)
    else:
        result = _cover(model.totals, ou_line)
    # Away/Under คือกระจกเงาของ Home/Over
    return result if side in ('AH Home', 'OU Over') else result[::-1]


def effective_win_rate(p_win, p_half_win, p_push, p_half_loss, p_loss):
    """รวม 5 สถานะเป็น win rate เดียว: ชนะครึ่งนับ 0.5, ไม่นับ push ในฐาน"""
    base = p_win + p_half_win + p_half_loss + p_loss
    if base <= 0:
        return 0.0
    return (p_win + p_half_win * 0.5) / base


# ── Auto-Fit λ ────────────────────────────────────────────────────────
def _market_view(lh, la, ou_line, rho=-0.10):
    """(P(home), P(draw), P(away), P(over), P(under)) จาก λ — ไว้เทียบกับตลาด"""
    margins, totals = score_distributions(lh, la, rho)
    p_h = sum(p for d, p in margins.items() if d > 0)
    p_a = sum(p for d, p in margins.items() if d < 0)
    fl = math.floor(ou_line)
    rem = ou_line - fl
    if rem == 0.25:
        p_over = sum(p for k, p in totals.items() if k > fl) + totals.get(fl, 0) * 0.5
    elif rem == 0.75:
        p_over = sum(p for k, p in totals.items() if k > fl + 1) + totals.get(fl + 1, 0) * 0.5
    else:
        p_over = sum(p for k, p in totals.items() if k > fl)
    if rem in (0.25, 0.5, 0.75):
        p_under = 1 - p_over
    else:
        p_under = sum(p for k, p in totals.items() if k < fl)
    return p_h, margins.get(0, 0.0), p_a, p_over, p_under


def reverse_engineer_lambda(p_h_mkt, p_d_mkt, p_a_mkt, p_over_mkt, p_under_mkt, ou_line):
    """Nelder-Mead simplex (pure Python) — fit λ ให้ตรงกับตลาดทั้ง 1X2+OU"""
    target = (p_h_mkt, p_d_mkt, p_a_mkt, p_over_mkt, p_under_mkt)

    def loss(params):
        lh, la = params
        if lh < 0.1 or la < 0.1 or lh > 8.0 or la > 8.0: return 1e6
        return sum((m - t) ** 2 for m, t in zip(_market_view(lh, la, ou_line), target))

    initial_et = ou_line + 0.30
    initial_sup = (p_h_mkt - p_a_mkt) * (initial_et ** 0.80)
    lh0 = max(0.3, (initial_et + initial_sup) / 2)
    la0 = max(0.3, (initial_et - initial_sup) / 2)
    simplex = [[lh0, la0], [lh0+0.1, la0], [lh0, la0+0.1]]
    values = [loss(p) for p in simplex]

    for _ in range(150):
        order = sorted(range(3), key=lambda i: values[i])
        simplex = [simplex[i] for i in order]
        values  = [values[i] for i in order]
        if values[0] < 1e-6: break
        centroid = [(simplex[0][0]+simplex[1][0])/2, (simplex[0][1]+simplex[1][1])/2]
        reflected = [2*centroid[0]-simplex[2][0], 2*centroid[1]-simplex[2][1]]
        f_r = loss(reflected)
        if values[0] <= f_r < values[1]:
            simplex[2] = reflected; values[2] = f_r
        elif f_r < values[0]:
            expanded = [centroid[0]+2*(reflected[0]-centroid[0]), centroid[1]+2*(reflected[1]-centroid[1])]
            f_e = loss(expanded)
            if f_e < f_r: simplex[2]=expanded; values[2]=f_e
            else: simplex[2]=reflected; values[2]=f_r
        else:
            contracted = [centroid[0]+0.5*(simplex[2][0]-centroid[0]), centroid[1]+0.5*(simplex[2][1]-centroid[1])]
            f_c = loss(contracted)
            if f_c < values[2]: simplex[2]=contracted; values[2]=f_c
            else:
                simplex[1] = [simplex[0][0]+0.5*(simplex[1][0]-simplex[0][0]), simplex[0][1]+0.5*(simplex[1][1]-simplex[0][1])]
                simplex[2] = [simplex[0][0]+0.5*(simplex[2][0]-simplex[0][0]), simplex[0][1]+0.5*(simplex[2][1]-simplex[0][1])]
                values[1] = loss(simplex[1]); values[2] = loss(simplex[2])

    final_loss = values[0]
    converged = final_loss < 0.01
    return simplex[0][0], simplex[0][1], final_loss, converged
