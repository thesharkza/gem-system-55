"""🧪 BACKTEST LAB — ทดสอบสมมุติฐาน Stat-vs-Market จากคู่ที่มีผลแล้ว"""
import streamlit as st

from ..config import EXTREME_DIVERGENCE_THRESHOLD, MODERATE_DIVERGENCE_THRESHOLD, TIER_COLORS
from ..settlement import is_settled, settle_record, tally
from ..signals import (
    ah_home_confidence, is_ah_combo, is_bad_away_form, is_high_ah_overround, is_ou_combo, stat_side,
)
from ..utils import is_missing, nz
from .components import divider, html, label

SIM_ODDS = 1.90
SIM_STAKE = 100

# (ชื่อ, เงื่อนไขว่าเข้าสัญญาณ, ฝั่งที่เล่น)
EDGE_DEFS = [
    ('🏠 AH HOME ≥4/5 สัญญาณ → Home', lambda p: ah_home_confidence(p)[0] >= 4, lambda p: 'AH Home'),
    ('⭐ AH COMBO: O/U สูง + เยือนแย่', is_ah_combo, stat_side),
    ('⭐ OU COMBO: O/U สูง + เสียเยอะ → Over', is_ou_combo, lambda p: 'OU Over'),
    ('ค่าน้ำ AH สูง (>104.7%) [เดี่ยว]', is_high_ah_overround, stat_side),
    ('ทีมเยือนฟอร์มแย่ (≤40%) [เดี่ยว]', is_bad_away_form, stat_side),
]


def render(records):
    label('◈ 🧪 HYPOTHESIS LAB')
    st.caption("ทดสอบสมมุติฐาน Stat-vs-Market จากข้อมูลจริงใน Supabase (settle แล้ว)")
    settled = [p for p in records if is_settled(p)]

    if len(settled) < 3:
        html(
            '<div style="background:#0d1e2e;border-left:3px solid #ffd600;padding:16px 20px;'
            'border-radius:0 8px 8px 0;">'
            '<div style="font-family:\'Exo 2\';font-size:1rem;color:#ffd600;font-weight:700;">'
            '⏳ ข้อมูลยังไม่พอ</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.85rem;color:#c8e6d4;margin-top:6px;">'
            f'มี {len(settled)} เคสที่ settle แล้ว — ต้องการอย่างน้อย 15-20 เคสเพื่อเริ่มมีความหมายทางสถิติ'
            '</div></div>'
        )
    else:
        _overview(len(settled), len(records) - len(settled))
        _divergence_buckets(settled)
        _strategies(settled)
        _goals_by_tier(settled)
        _edge_tracking(settled)

    divider()
    html(
        '<div style="font-family:\'Rajdhani\';font-size:0.72rem;color:#4a7a60;">'
        'ⓘ อ่านจาก Supabase (ถาวร) — อัปเดตอัตโนมัติเมื่อมีเคส settle เพิ่ม</div>'
    )


def _ci95_low(k, n):
    """ขอบล่างของช่วงเชื่อมั่น 95% ของสัดส่วน k/n (normal approx)"""
    p = k / n
    return max(0, p - 1.96 * (max(p * (1 - p), 1e-9) / n) ** 0.5)


def _overview(n_settled, n_pending):
    html(
        '<div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px;">'
        '<div style="flex:1;min-width:100px;background:#0d1e2e;border-radius:8px;padding:12px 14px;text-align:center;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:1.6rem;color:#00ff88;">{n_settled}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.7rem;color:#7a9a88;">SETTLED</div></div>'
        '<div style="flex:1;min-width:100px;background:#0d1e2e;border-radius:8px;padding:12px 14px;text-align:center;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:1.6rem;color:#ffd600;">{n_pending}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.7rem;color:#7a9a88;">PENDING</div></div>'
        '<div style="flex:1;min-width:100px;background:#0d1e2e;border-radius:8px;padding:12px 14px;text-align:center;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:1.6rem;color:#00b4ff;">{n_settled+n_pending}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.7rem;color:#7a9a88;">TOTAL</div></div>'
        '</div>'
    )


def _divergence_buckets(settled):
    label('◈ STAT-DIVERGENCE — ใครทำนายแม่นกว่า')
    st.caption("เมื่อ Stat ต่างจากตลาดมากขึ้น ใครทำนายผลแพ้ชนะแม่นกว่ากัน")

    buckets = [(0, MODERATE_DIVERGENCE_THRESHOLD, "LOW", "<15%", "#4a7a60"),
               (MODERATE_DIVERGENCE_THRESHOLD, EXTREME_DIVERGENCE_THRESHOLD, "MODERATE", "15-40%", "#ff8c00"),
               (EXTREME_DIVERGENCE_THRESHOLD, 1.01, "EXTREME", "≥40%", "#ff3b5c")]

    for lo, hi, name, rng, color in buckets:
        sub = [p for p in settled if lo <= abs(nz(p.get('divergence_wl'))) < hi]
        n = len(sub)
        mkt = sum(1 for p in sub if p.get('wl_winner')=='market')
        stat = sum(1 for p in sub if p.get('wl_winner')=='stat')
        neu = sum(1 for p in sub if p.get('wl_winner')=='neutral')
        dec = mkt + stat
        if n == 0:
            continue
        mkt_pct = mkt/dec*100 if dec>0 else 0
        stat_pct = stat/dec*100 if dec>0 else 0
        # bar แสดงสัดส่วน market vs stat
        winner_txt = ""
        if dec > 0:
            lo_c = _ci95_low(max(mkt, stat), dec)
            w_name = "Market" if mkt>=stat else "Stat"
            sig = "✅ ชัดเจน" if lo_c > 0.5 else "⚠️ ยังไม่ชัด"
            winner_txt = f"{w_name} แม่นกว่า {max(mkt_pct,stat_pct):.0f}% · {sig}"

        # AH bet จริง (เล่นตามฝั่ง stat) ในแต่ละ bucket — ต่างจาก wl_winner
        ah_w, ah_l, _ = tally(sub, stat_side)
        ah_dec = ah_w + ah_l
        ah_wr = ah_w / ah_dec * 100 if ah_dec > 0 else 0
        ah_txt = f"เล่น AH ตาม Stat: {ah_wr:.0f}% (W{ah_w}-L{ah_l})" if ah_dec > 0 else ""

        html(
            '<div style="background:#0d1e2e;border-radius:10px;padding:14px 16px;margin-bottom:10px;'
            f'border-left:3px solid {color};">'
            '<div style="display:flex;justify-content:space-between;margin-bottom:8px;">'
            f'<span style="font-family:\'Exo 2\';font-weight:700;color:{color};font-size:0.9rem;">'
            f'{name} <span style="color:#5a7a68;font-size:0.75rem;">({rng})</span></span>'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:#7a9a88;">n={n}</span>'
            '</div>'
            # สัดส่วน bar
            '<div style="display:flex;height:26px;border-radius:5px;overflow:hidden;background:#060c10;">'
            f'<div style="width:{mkt_pct}%;background:linear-gradient(90deg,#0088cc,#00b4ff);'
            'display:flex;align-items:center;justify-content:center;font-family:\'Share Tech Mono\';'
            f'font-size:0.72rem;color:#fff;">{f"Mkt {mkt}" if mkt_pct>15 else ""}</div>'
            f'<div style="width:{stat_pct}%;background:linear-gradient(90deg,#7d3c98,#9b59b6);'
            'display:flex;align-items:center;justify-content:center;font-family:\'Share Tech Mono\';'
            f'font-size:0.72rem;color:#fff;">{f"Stat {stat}" if stat_pct>15 else ""}</div>'
            '</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#c8e6d4;margin-top:6px;">'
            f'<span style="color:#9b8bb5;">[Calibration]</span> {winner_txt} · เสมอ {neu}</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#7dd87d;margin-top:2px;">'
            f'<span style="color:#5a9a6a;">[เดิมพันจริง]</span> {ah_txt}</div>'
            '</div>'
        )


def _run_strategy(pool, mode):
    """จำลองเล่น AH: follow=ตาม Stat, skip=ข้าม Moderate, flip=พลิก Moderate, low=เฉพาะ Low

    คืน (จำนวนบิล, pnl, roi %, ชนะ, แพ้)
    """
    def pick(p):
        div = abs(nz(p.get('divergence_wl')))
        moderate = MODERATE_DIVERGENCE_THRESHOLD <= div < EXTREME_DIVERGENCE_THRESHOLD
        side = stat_side(p)
        if mode == 'skip' and moderate or mode == 'low' and div >= MODERATE_DIVERGENCE_THRESHOLD:
            return None
        if mode == 'flip' and moderate:
            return 'AH Away' if side == 'AH Home' else 'AH Home'
        return side

    w, l, push = tally(pool, pick)
    bets = w + l + push
    pnl = 0.0
    for p in pool:
        side = pick(p)
        if side:
            win, loss = settle_record(p, side)
            pnl += SIM_STAKE * (win * (SIM_ODDS - 1) - loss)
    roi = pnl / (bets * SIM_STAKE) * 100 if bets else 0
    return bets, pnl, roi, w, l


def _strategies(settled):
    label('◈ เทียบกลยุทธ์ Gate 5 (AH จริง)', 'margin-top:18px;')
    st.caption("จำลองเล่น AH ตามแต่ละกลยุทธ์ บนข้อมูลจริง (odds 1.90, flat 100/บิล)")

    pool = [p for p in settled if not is_missing(p.get('ah_line'))]
    strats = [
        ('follow', 'A · ตาม Stat ทุกเคส', '#7a9a88'),
        ('skip', 'B · ข้าม Moderate (SKIP) ⭐', '#00ff88'),
        ('flip', 'C · พลิกตามตลาด (FLIP)', '#00b4ff'),
        ('low', 'D · เล่นเฉพาะ Low', '#9b59b6'),
    ]
    # หา max abs ROI เพื่อ scale bar
    results = {code: _run_strategy(pool, code) for code,_,_ in strats}
    max_roi = max(abs(r[2]) for r in results.values()) or 1

    for code, title, color in strats:
        bets, pnl, roi, w, l = results[code]
        bar_w = abs(roi)/max_roi*50  # ครึ่งความกว้าง (center=50%)
        roi_color = "#00ff88" if roi>=0 else "#ff3b5c"
        # bar จาก center
        if roi >= 0:
            bar_html = (f'<div style="position:absolute;left:50%;width:{bar_w}%;height:100%;'
                       f'background:linear-gradient(90deg,{roi_color}66,{roi_color});border-radius:0 4px 4px 0;"></div>')
        else:
            bar_html = (f'<div style="position:absolute;right:50%;width:{bar_w}%;height:100%;'
                       f'background:linear-gradient(90deg,{roi_color},{roi_color}66);border-radius:4px 0 0 4px;"></div>')
        html(
            '<div style="background:#0d1e2e;border-radius:8px;padding:10px 14px;margin-bottom:8px;'
            f'border-left:3px solid {color};">'
            '<div style="display:flex;justify-content:space-between;margin-bottom:6px;">'
            f'<span style="font-family:\'Rajdhani\';font-size:0.85rem;color:#c8e6d4;font-weight:600;">{title}</span>'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.9rem;color:{roi_color};font-weight:700;">'
            f'ROI {roi:+.1f}%</span></div>'
            '<div style="position:relative;height:14px;background:#060c10;border-radius:4px;overflow:hidden;">'
            '<div style="position:absolute;left:50%;width:1px;height:100%;background:#3a5a48;"></div>'
            f'{bar_html}</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.7rem;color:#7a9a88;margin-top:4px;">'
            f'{bets} บิล · ชนะ {w} แพ้ {l} · PnL ฿{pnl:+,.0f}</div>'
            '</div>'
        )

    html(
        '<div style="background:#0d1e2e;border-left:3px solid #00ff88;padding:10px 14px;'
        'border-radius:0 6px 6px 0;margin-top:6px;">'
        '<span style="font-family:\'Rajdhani\';font-size:0.78rem;color:#c8e6d4;">'
        '💡 SKIP (⭐ default) เลือกเป็นค่าเริ่มต้นเพราะปลอดภัยสุด — ข้ามเคสที่ Stat สวนตลาด '
        'ในโซน Moderate ที่พิสูจน์แล้วว่า Stat มักพลาด</span></div>'
    )


def _goals_by_tier(settled):
    label('◈ Total Goals — Stat มี edge ในลีกไหน', 'margin-top:18px;')
    any_tier = False
    for tier in ['women','cup_no_rank','niche','major']:
        sub = [p for p in settled if p.get('league_tier') == tier and not is_missing(p.get('goals_winner'))]
        n=len(sub)
        if n==0: continue
        any_tier=True
        stat=sum(1 for p in sub if p.get('goals_winner')=='stat')
        mkt=sum(1 for p in sub if p.get('goals_winner')=='market')
        dec=stat+mkt
        stat_pct = stat/dec*100 if dec>0 else 0
        tc = TIER_COLORS.get(tier,'#4a7a60')
        edge = "Stat มี edge" if stat_pct>55 else ("ตลาดดีกว่า" if stat_pct<45 else "เสมอตัว")
        html(
            '<div style="background:#0d1e2e;border-radius:8px;padding:10px 14px;margin-bottom:8px;'
            f'border-left:3px solid {tc};">'
            '<div style="display:flex;justify-content:space-between;">'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.82rem;color:{tc};">{tier}</span>'
            '<span style="font-family:\'Rajdhani\';font-size:0.75rem;color:#c8e6d4;">'
            f'Stat {stat_pct:.0f}% · {edge}</span></div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.7rem;color:#7a9a88;margin-top:3px;">'
            f'n={n} · Stat ชนะ {stat} / Market ชนะ {mkt}</div></div>'
        )
    if not any_tier:
        st.caption("ยังไม่มีข้อมูล goals_winner เพียงพอ")


def _edge_tracking(settled):
    label('🧪 ติดตามสัญญาณเสริม (ทดลอง)', 'margin-top:18px;')
    st.caption("ดูว่าสัญญาณที่ 'ดูมีแนวโน้ม' ยัง hold ไหมเมื่อข้อมูลมากขึ้น — ยังไม่ใช้ตัดสินใจอัตโนมัติ")

    pool = [p for p in settled if not is_missing(p.get('ah_line'))]
    for title, has_signal, side_of in EDGE_DEFS:
        w1, l1, _ = tally([p for p in pool if has_signal(p)], side_of)
        w0, l0, _ = tally([p for p in pool if not has_signal(p)], side_of)
        n_with, n_without = w1 + l1, w0 + l0
        wr_with = w1 / n_with * 100 if n_with else 0
        wr_without = w0 / n_without * 100 if n_without else 0
        diff = wr_with - wr_without
        # bar เทียบ
        diff_color = "#00ff88" if diff > 5 else ("#ff8c00" if diff < -5 else "#7a9a88")
        if n_with >= 30:
            stable_note = "✅ ข้อมูลพอเริ่มเชื่อได้"
        elif n_with >= 15:
            stable_note = "⚠️ ข้อมูลปานกลาง"
        else:
            stable_note = "🔸 ข้อมูลยังน้อย"
        html(
            '<div style="background:#0d1e2e;border-radius:8px;padding:12px 16px;margin-bottom:8px;'
            f'border-left:3px solid {diff_color};">'
            '<div style="display:flex;justify-content:space-between;margin-bottom:6px;">'
            '<span style="font-family:\'Rajdhani\';font-size:0.85rem;color:#c8e6d4;font-weight:600;">'
            f'{title}</span>'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.85rem;color:{diff_color};">'
            f'{diff:+.0f}%</span></div>'
            '<div style="display:flex;gap:14px;font-family:\'Rajdhani\';font-size:0.74rem;color:#7a9a88;">'
            f'<span>มีสัญญาณ: <b style="color:#00ff88;">{wr_with:.0f}%</b> (n={n_with})</span>'
            f'<span>ไม่มี: <b style="color:#ff8c00;">{wr_without:.0f}%</b> (n={n_without})</span>'
            f'<span>· {stable_note}</span></div></div>'
        )
    html(
        '<div style="background:#1e1505;border-left:3px solid #ff8c00;padding:8px 12px;'
        'border-radius:0 6px 6px 0;margin-top:4px;">'
        '<span style="font-family:\'Rajdhani\';font-size:0.72rem;color:#c8e6d4;">'
        '⚠️ สัญญาณเหล่านี้ยังไม่ผ่าน robustness test (split-half ไม่นิ่ง) '
        'รอข้อมูล 30+ บิลต่อกลุ่มก่อนพิจารณาใช้จริง</span></div>'
    )
