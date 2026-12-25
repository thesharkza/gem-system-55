"""🧭 Sidebar — ตั้งค่าเงินทุนและโหมด Gate 5"""
from dataclasses import dataclass

import streamlit as st

from ..config import (
    GATE2_MIN_WINRATE, GATE4_MAX_DIVERGENCE, GATE5_MODE_FLIP, GATE5_MODE_REDUCE,
    GATE5_MODE_SKIP, ODDS_MAX, ODDS_MIN, PAPER_PHASE,
)
from .components import divider, html, label


@dataclass(frozen=True)
class Settings:
    bankroll: float
    phase: int
    gate5_mode: str
    auto_fit: bool


def render() -> Settings:
    st.session_state.setdefault('bankroll', 30000.0)
    html(
        '<div style="text-align:center;padding:10px 0 16px 0;">'
        '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.3rem;color:#00ff88;">'
        '🎯 GEM 5.0</div>'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.65rem;color:#4a7a60;'
        'letter-spacing:0.1em;">STAT-VS-MARKET EDITION</div></div>'
    )
    divider()

    paper = st.toggle("📓 โหมดจดผล (ไม่ลงเงินจริง)", value=True, key='paper_mode',
                      help="คู่ที่บันทึกจะมีเงินเดิมพัน 0 ฿ และไม่รวมในผลเดิมพันจริงของ DASHBOARD")
    if paper:
        st.caption("บันทึกทุกคู่ตามปกติ แล้วดูผลที่ tab 📓 จดผล")
    divider()

    label('◈ BANKROLL MANAGEMENT')
    bankroll = st.number_input("Bankroll (฿)", min_value=1000.0, step=1000.0,
                                key='bankroll', format="%.0f")
    bet_phase = st.radio(
        "Betting Phase",
        options=[1, 2],
        format_func=lambda x: "Phase 1 — Fixed 2% (Calibration)" if x == 1
                               else "Phase 2 — Dynamic 2/3/5%",
        key='bet_phase',
        disabled=paper,
    )
    if paper:
        st.caption("💰 โหมดจดผล: ไม่ลงเงิน")
    elif bet_phase == 1:
        st.caption(f"💰 ทุกบิลลง **{bankroll*0.02:,.0f} ฿** (2%)")
    else:
        st.caption(f"💰 Weak 2%={bankroll*0.02:,.0f}฿ · Medium 3%={bankroll*0.03:,.0f}฿ · "
                   f"Strong 5%={bankroll*0.05:,.0f}฿")

    divider()
    label('◈ GATE 5 STRATEGY')
    st.caption("จากข้อมูลล่าสุด 97 เคส: โซน Stat สวนตลาด 15-40% เกือบ 50/50 (ไม่มี edge ชัด)")
    gate5_mode = st.radio(
        "โหมด Gate 5 (Stat-Divergence)",
        options=[GATE5_MODE_SKIP, GATE5_MODE_REDUCE, GATE5_MODE_FLIP],
        format_func=lambda x: {
            GATE5_MODE_SKIP: "🛡️ SKIP — ข้ามเคส Moderate-against (ปลอดภัยสุด, แนะนำ)",
            GATE5_MODE_REDUCE: "⚖️ REDUCE — ลด bet โซนเสี่ยง (กลาง)",
            GATE5_MODE_FLIP: "⚡ FLIP — พลิกตามตลาด (รุก — สัญญาณจางแล้ว ไม่แนะนำ)",
        }[x],
        key='gate5_mode',
    )
    if gate5_mode == GATE5_MODE_FLIP:
        st.warning("⚡ โหมด FLIP: เคยให้ ROI ดีตอน sample เล็ก แต่ข้อมูลล่าสุด 97 เคส "
                  "โซน Moderate กลับมาเกือบ 50/50 — สัญญาณ 'ตลาดถูกกว่า' "
                  "จางหายแล้ว ไม่แนะนำ FLIP อีกต่อไป ใช้ SKIP จะปลอดภัยกว่า")

    divider()
    label('◈ GATE THRESHOLDS (Fixed)')
    html(
        '<div style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:#c8e6d4;line-height:1.8;">'
        'Gate 1 — Market Quality: ≤106% OR<br>'
        f'Gate 2 — Win Probability: ≥{GATE2_MIN_WINRATE*100:.0f}%<br>'
        f'Gate 3 — Odds Range: {ODDS_MIN}–{ODDS_MAX}<br>'
        f'Gate 4 — Math-Market Agree: ≤{GATE4_MAX_DIVERGENCE*100:.0f}% Δ<br>'
        f'Gate 5 — Stat-Divergence: {gate5_mode.upper()} mode</div>'
    )

    divider()
    auto_fit_lambda = st.checkbox("🎯 Auto-Fit λ to Market", value=True)

    divider()
    st.caption(
        "ℹ️ v5.0: Gate 5 ใหม่ใช้หลักฐานจาก 12 เคส reference (เก็บนอกระบบ) "
        "— extreme divergence (≥40%) เตือนให้เชื่อ Market, low-liquidity market "
        "(women's/cup) อาจมี Stat edge ใน Total Goals. Gate 5 ไม่บล็อกบิล "
        "แต่ทุก prediction ถูกบันทึกเพื่อ backtest ในอนาคต"
    )
    return Settings(bankroll, PAPER_PHASE if paper else bet_phase, gate5_mode, auto_fit_lambda)
