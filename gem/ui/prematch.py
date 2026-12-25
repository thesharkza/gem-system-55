"""📋 PRE-MATCH — กรอกราคา/สถิติ, วิเคราะห์, บันทึก"""
import pandas as pd
import streamlit as st

from .. import db
from ..analysis import MatchInput, TeamForm, analyze, decide, to_record
from ..config import PAPER_PHASE, TIER_COLORS
from ..odds import parse_line, parse_match_text
from ..paper import RULE_LABEL, matches_rule
from .components import BLUE, GREEN, MUTED, ORANGE, RED, YELLOW, divider, html, label

SIGNAL_COLORS = {'warning': RED, 'info': YELLOW, 'success': GREEN,
                 'opportunity': BLUE, 'neutral': MUTED}

# key จาก parse_match_text → (session_state key ของ widget, ชื่อที่แสดง)
PARSED_FIELDS = {
    'home_team': ('home_team_val', 'ทีมเหย้า'),
    'away_team': ('away_team_val', 'ทีมเยือน'),
    'h1x2': ('h1x2_val', '1X2 Home'),
    'd1x2': ('d1x2_val', '1X2 Draw'),
    'a1x2': ('a1x2_val', '1X2 Away'),
    'ah_line_raw': ('_hdp_line_str', 'AH Line'),
    'ah_home_odds': ('hdp_h_w_val', 'AH Home Odds'),
    'ah_away_odds': ('hdp_a_w_val', 'AH Away Odds'),
    'ou_line_raw': ('_ou_line_str', 'OU Line'),
    'ou_over_odds': ('ou_over_w_val', 'OU Over'),
    'ou_under_odds': ('ou_under_w_val', 'OU Under'),
}

FORM_KEYS = [f'stats_{team}_{k}' for team in ('home', 'away') for k in ('w', 'd', 'l', 'gf', 'ga')]
ODDS_KEYS = ['h1x2_val', 'd1x2_val', 'a1x2_val', 'hdp_h_w_val', 'hdp_a_w_val',
             'ou_over_w_val', 'ou_under_w_val']

# ค่าเมื่อกด "ล้างข้อมูลทั้งหมด"
CLEARED = {
    **dict.fromkeys(ODDS_KEYS, 0.0), **dict.fromkeys(FORM_KEYS, 0),
    **dict.fromkeys(['home_team_val', 'away_team_val', 'league_val', 'raw_paste_text'], ""),
    '_hdp_line_str': "0", '_ou_line_str': "2.5",
    'stats_home_rank': "-", 'stats_away_rank': "-", 'stats_temp': 25,
}
DEFAULTS = {**CLEARED, 'h1x2_val': 1.0, 'd1x2_val': 1.0, 'a1x2_val': 1.0}


def render(settings):
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)
    _apply_pending()
    _text_parser()
    divider()
    match = _inputs()

    if not match.has_odds:
        st.info("👆 กรอกราคาให้ครบทุกช่อง (1X2 + AH + OU) เพื่อเริ่มวิเคราะห์")
        return
    if not match.has_stats:
        st.info("👆 กรอกสถิติ 5 นัดล่าสุดให้ครบทั้ง Home และ Away (v5.0 บังคับกรอกเพื่อเก็บข้อมูล backtest)")
        return

    analysis = analyze(match, auto_fit=settings.auto_fit)
    decision = decide(analysis, settings.bankroll, settings.phase, settings.gate5_mode)
    _show_probabilities(analysis)
    _show_scanner(analysis)
    divider()
    _show_decision(analysis, decision, paper=settings.phase == PAPER_PHASE)
    divider()
    _save_button(analysis, decision, settings)


def _apply_pending():
    """ใส่ค่าที่ parse/clear ไว้ — ต้องทำก่อนสร้าง widget (ข้อจำกัดของ Streamlit)"""
    parsed = st.session_state.pop('_pending_parse_data', None)
    if parsed is not None:
        filled = []
        for field, (key, title) in PARSED_FIELDS.items():
            if field in parsed:
                value = parsed[field]
                st.session_state[key] = str(value) if field == 'ou_line_raw' else value
                filled.append(title)
        st.session_state['_parse_filled_fields'] = filled
    if st.session_state.pop('_pending_clear', False):
        st.session_state.update(CLEARED)


def _text_parser():
    with st.expander("📋 TEXT PARSER — วางข้อความราคาเพื่อ Auto-Fill", expanded=False):
        filled = st.session_state.pop('_parse_filled_fields', None)
        if filled is not None:
            if filled:
                st.success(f"✅ Auto-fill สำเร็จ {len(filled)} ช่อง: {', '.join(filled)}")
            else:
                st.warning("⚠️ ไม่พบข้อมูลที่ parse ได้ — ตรวจรูปแบบข้อความอีกครั้ง")

        st.caption(
            "ⓘ รูปแบบ: [ทีมเหย้า] VS [ทีมเยือน] ตามด้วย เหย้า/เสมอ/เยือน (1X2), "
            "เหย้า/AH [line]/เยือน (Asian Handicap), สูง/สูง-ต่ำ [line]/ต่ำ (Over-Under)"
        )
        raw_text = st.text_area(
            "วางข้อความที่นี่",
            height=180,
            placeholder=("คาซัวรินา เอฟซี VS ดาร์วิน ฮาร์ทส์\n"
                        "เหย้า 3.48\nเสมอ 4.43\nเยือน 1.64\n"
                        "เหย้า 0.99\nAH -0.5/1\nเยือน 0.85\n"
                        "สูง 0.94\nสูง/ต่ำ 4.5\nต่ำ 0.88"),
            key="raw_paste_text"
        )
        pc1, pc2 = st.columns(2)
        with pc1:
            if st.button("⚡ Parse & Auto-Fill", width='stretch', type="primary"):
                if raw_text.strip():
                    st.session_state['_pending_parse_data'] = parse_match_text(raw_text)
                    st.rerun()
                else:
                    st.warning("⚠️ กรุณาวางข้อความก่อน")
        with pc2:
            if st.button("🗑️ ล้างข้อมูลทั้งหมด", width='stretch'):
                st.session_state['_pending_clear'] = True
                st.rerun()


def _form_input(team, title, color):
    """กรอกสถิติ 5 นัดของ 1 ทีม"""
    html(f'<div style="color:{color};font-family:\'Share Tech Mono\';font-size:0.78rem;">'
         f'{title} (5 นัดล่าสุด)</div>')

    def number(text, field, *limits):
        return st.number_input(text, 0, *limits, key=f'stats_{team}_{field}')

    return TeamForm(
        w=number("Wins(5)", 'w', 5), d=number("Draws(5)", 'd', 5), l=number("Losses(5)", 'l', 5),
        gf=number("Goals For(5g)", 'gf'), ga=number("Goals Against(5g)", 'ga'),
        rank=st.text_input("Rank ('-' if cup)", key=f'stats_{team}_rank'))


def _inputs() -> MatchInput:
    label('◈ MATCH INFO')
    mc_name1, mc_name2 = st.columns(2)
    home_team = mc_name1.text_input("ทีมเหย้า (Home)", placeholder="เช่น Liverpool", key='home_team_val')
    away_team = mc_name2.text_input("ทีมเยือน (Away)", placeholder="เช่น Man City", key='away_team_val')
    league_name = st.text_input("ลีก / รายการแข่งขัน", key='league_val',
                                placeholder="เช่น Premier League, FIFA World Cup")

    label('◈ MATCH ODDS', 'margin-top:10px;')
    mc1, mc2, mc3 = st.columns(3)
    with mc1:
        html('<div class="gem-panel"><div class="gem-label">1X2</div>')
        h1x2 = st.number_input("HOME", format="%.2f", key="h1x2_val")
        d1x2 = st.number_input("DRAW", format="%.2f", key="d1x2_val")
        a1x2 = st.number_input("AWAY", format="%.2f", key="a1x2_val")
        html('</div>')
    with mc2:
        html('<div class="gem-panel"><div class="gem-label">ASIAN HANDICAP</div>')
        hdp_line_str = st.text_input("LINE (+ เจ้าบ้านต่อ / - ทีมเยือนต่อ)",
                                      key="_hdp_line_str")
        hdp_h_w = st.number_input("HOME ODDS", format="%.2f", key="hdp_h_w_val")
        hdp_a_w = st.number_input("AWAY ODDS", format="%.2f", key="hdp_a_w_val")
        html('</div>')
    with mc3:
        html('<div class="gem-panel"><div class="gem-label">TOTAL GOALS (O/U)</div>')
        ou_line_str = st.text_input("LINE", key="_ou_line_str")
        ou_over_w  = st.number_input("OVER",  format="%.2f", key="ou_over_w_val")
        ou_under_w = st.number_input("UNDER", format="%.2f", key="ou_under_w_val")
        html('</div>')

    # ── Stats Input — บังคับกรอกใน v5.0 เพื่อเก็บข้อมูล backtest ──
    label('◈ 📋 STAT INPUT (บังคับกรอก — ใช้สำหรับ Gate 5 + Backtest)', 'margin-top:10px;color:#9b59b6;border-color:#9b59b6;')
    st.caption("ⓘ v5.0 บังคับกรอกสถิติทุกครั้งเพื่อให้ทุก prediction ถูกบันทึกสำหรับ backtest ในอนาคต")

    sc1, sc2 = st.columns(2)
    with sc1:
        home = _form_input('home', '🏠 HOME', GREEN)
    with sc2:
        away = _form_input('away', '✈️ AWAY', ORANGE)
    temp = st.number_input("🌡️ Stadium Temp (°C)", -20, 50, key="stats_temp")

    for name, form in (("Home", home), ("Away", away)):
        if form.games != 5:
            st.warning(f"⚠️ {name} W+D+L = {form.games} ต้องครบ 5 นัด")
    divider()

    return MatchInput(
        home_team=home_team, away_team=away_team, league=league_name,
        h1x2=h1x2, d1x2=d1x2, a1x2=a1x2,
        ah_line=parse_line(hdp_line_str), ah_home_odds=hdp_h_w, ah_away_odds=hdp_a_w,
        ou_line=abs(parse_line(ou_line_str)), ou_over_odds=ou_over_w, ou_under_odds=ou_under_w,
        home=home, away=away, temp=temp)


def _show_probabilities(a):
    ph, pd_, pa = a.market_1x2
    g5 = a.gate5
    label('◈ PROBABILITY ENGINE')
    p1, p2, p3 = st.columns(3)
    p1.metric("HOME WIN", f"{ph*100:.1f}%")
    p2.metric("DRAW", f"{pd_*100:.1f}%")
    p3.metric("AWAY WIN", f"{pa*100:.1f}%")

    if a.fit_loss is not None:
        fit_color = "#00ff88" if a.fit_converged else "#ff8c00"
        fit_status = "✅ CONVERGED" if a.fit_converged else "⚠️ DIVERGED"
        html(
            f'<div style="background:#0d1e2e;border-left:3px solid {fit_color};'
            'padding:8px 12px;margin-top:6px;border-radius:0 4px 4px 0;">'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:{fit_color};">'
            f'🎯 AUTO-FIT λ — {fit_status}</span><br>'
            '<span style="font-family:\'Share Tech Mono\';font-size:0.72rem;color:#c8e6d4;">'
            f'λ_home={a.model.lambda_home:.3f} · λ_away={a.model.lambda_away:.3f} · loss={a.fit_loss:.5f}</span></div>'
        )

    divider()

    # ── Market Quality ──
    label('◈ MARKET QUALITY')
    mq1, mq2 = st.columns(2)
    mq1.metric("AH Overround", f"{a.ah_overround:.2f}%")
    mq2.metric("OU Overround", f"{a.ou_overround:.2f}%")

    divider()

    tier_color = TIER_COLORS.get(g5['league_tier'], '#4a7a60')
    html(
        f'<div class="gem-label" style="color:{tier_color};border-color:{tier_color};">'
        '◈ 🧪 GATE 5 — STAT-DIVERGENCE FILTER '
        f'[{g5["league_tier"].upper()}]</div>'
    )
    g5c1, g5c2 = st.columns(2)
    g5c1.metric("Stat P(Home)", f"{g5['stat_p_home']*100:.0f}%",
                f"Δ{g5['divergence_wl']*100:+.0f}% vs Market")
    g5c2.metric("Stat Total Goals", f"{g5['stat_total']:.2f}",
                f"Δ{g5['divergence_goals']:+.2f} vs Line")

    for sig in g5['signals']:
        c = SIGNAL_COLORS.get(sig['type'], '#4a7a60')
        html(
            '<div class="signal-card" style="background:rgba(255,255,255,0.03);'
            f'border-left:3px solid {c};">'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.75rem;color:{c};">'
            f'{sig["title"]}</span><br>'
            '<span style="font-family:\'Rajdhani\';font-size:0.8rem;color:#c8e6d4;">'
            f'{sig["detail"]}</span></div>'
        )

    divider()


def _show_scanner(a):
    label('◈ 4-SIDE GATE SCANNER', 'margin-top:6px;')
    st.dataframe(pd.DataFrame([{
        "ฝั่ง": f"{s.name} ({s.line_display})",
        "Target": s.thai,
        "Win Rate": f"{s.win_rate*100:.1f}%",
        "Odds": f"{s.odds:.2f}",
        "Gates": f"{s.gates['gates_passed']}/4",
        "ผ่าน": "✅" if s.gates['all_pass'] else "❌",
    } for s in a.sides]), width='stretch', hide_index=True)


def _show_decision(a, d, paper=False):
    if d.status == 'no_signal':
        _show_no_signal(a)
    elif d.status == 'excluded_side':
        html(
            '<div class="signal-invalid">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.1rem;color:#ff8c00;">'
            f'🛡️ ข้ามคู่นี้ — เหลือแต่ {d.candidate.name}</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.88rem;color:#c8e6d4;margin-top:8px;">'
            'ฝั่งเดียวที่ผ่าน Gate คือทีมเยือน แต่ข้อมูล 236 เคสชี้ว่าทีมเยือน niche '
            'เสียเปรียบเชิงโครงสร้าง (WR ~45%) — ระบบจึงไม่แนะนำให้ลง</div>'
            '</div>'
        )
    elif d.status == 'gate5_skip':
        html(
            '<div class="signal-invalid">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.1rem;color:#ff8c00;">'
            '🛡️ GATE 5 SKIP — ข้ามคู่นี้</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.88rem;color:#c8e6d4;margin-top:8px;">'
            f'Best Bet ({d.candidate.name}) ตรงกับฝั่งที่ Stat เชียร์ในโซน {d.zone} '
            '— โซนนี้จากข้อมูลล่าสุดเล่นตาม Stat ได้ ~48-50% (ไม่มี edge ชัด) '
            'โหมด SKIP จึงข้ามเพื่อเลี่ยงความเสี่ยง<br>'
            '(เปลี่ยนโหมดที่ Sidebar ได้ถ้าต้องการเล่น)</div>'
            '</div>'
        )
    elif d.status == 'gate5_flip_skip':
        html(
            '<div class="signal-invalid">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.1rem;color:#ff8c00;">'
            '🛡️ GATE 5 FLIP — ข้ามคู่นี้</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.88rem;color:#c8e6d4;margin-top:8px;">'
            f'ควรพลิกจาก {d.candidate.name} ไปเล่นตามตลาด แต่ฝั่งตรงข้ามไม่ผ่าน Gate 1-4 ครบ '
            '— จึงข้ามเพื่อเลี่ยงการเล่นฝั่งที่อ่อนแอ</div>'
            '</div>'
        )
    else:
        _show_signal(d, paper)


def _show_signal(d, paper):
    best = d.best
    stake = "📓 โหมดจดผล — ไม่ลงเงินจริง" if paper else (
        f'💰 แนะนำลง: {d.bet_size:,.0f} ฿ ({d.tier_label}, {d.tier_pct*100:.0f}%'
        f'{f" × Gate5 {d.multiplier}" if d.multiplier != 1.0 else ""})')
    if d.override_score is not None:
        html(
            '<div style="background:linear-gradient(135deg,#0a2a18,#0d1e2e);'
            'border:1px solid #00ff8855;border-left:4px solid #00ff88;border-radius:8px;'
            'padding:12px 16px;margin:8px 0;">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.05rem;color:#00ff88;">'
            '🏠 GATE 5 OVERRIDE — เล่น AH Home ได้</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.85rem;color:#c8e6d4;margin-top:6px;">'
            f'แม้อยู่โซนเสี่ยง แต่ AH Home มีสัญญาณหนุนเจ้าบ้าน {d.override_score}/5 '
            '(home advantage — อดีต WR ~62%, เพิ่มสัญญาณราคาตลาด) '
            'จึงไม่ข้ามคู่นี้</div></div>'
        )
    if d.flipped:
        st.info(f"⚡ FLIP: พลิกจาก {d.candidate.name} → {best.name} (เชื่อตลาดแทน Stat ในโซน Moderate)")
    html(
        '<div class="signal-valid">'
        '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.1rem;color:#00ff88;">'
        f'🟢 SIGNAL VALID — {best.name} ({best.thai}) {best.line_display}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.95rem;color:#c8e6d4;margin-top:8px;">'
        f'Win Rate: <strong>{best.win_rate*100:.1f}%</strong> · '
        f'Odds: <strong>{best.odds:.2f}</strong> · '
        f'Gates: <strong>{best.gates["gates_passed"]}/4</strong></div>'
        '<div style="font-family:\'Share Tech Mono\';font-size:1.3rem;color:#00ff88;margin-top:10px;">'
        f'{stake}</div>'
        f'<div style="font-family:\'Rajdhani\';font-size:0.78rem;color:{d.confidence_color};margin-top:6px;">'
        f'{d.confidence_label}</div>'
        '</div>'
    )


def _show_no_signal(a):
    closest = max(a.sides, key=lambda s: s.gates['gates_passed'])
    failed_gates = [g['label'] for k, g in closest.gates.items()
                   if k in ('gate1', 'gate2', 'gate3', 'gate4') and not g['pass']]
    html(
        '<div class="signal-invalid">'
        '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.1rem;color:#ff3b5c;">'
        '🔴 NO SIGNAL — Skip คู่นี้</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.88rem;color:#c8e6d4;margin-top:8px;">'
        'ไม่มีฝั่งไหนผ่านทั้ง 4 gates บังคับ — '
        f'ใกล้สุดคือ <strong>{closest.name}</strong> ({closest.gates["gates_passed"]}/4)</div>'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:#ff8c00;margin-top:6px;">'
        f'ตกที่: {", ".join(failed_gates)}</div>'
        '</div>'
    )


def _save_button(a, d, settings):
    record = to_record(a, d, settings.bankroll, settings.phase)
    if settings.phase == PAPER_PHASE:
        if matches_rule(record):
            st.success(f"📓 คู่นี้เข้ากฎจดผล ({RULE_LABEL}) — บันทึกไว้ แล้วกลับมาใส่ราคาปิดที่ tab 📓 จดผล")
        else:
            st.caption("📓 คู่นี้ไม่เข้ากฎจดผล — บันทึกไว้ได้เพื่อเก็บข้อมูล แต่ไม่นับเป็นบิล")
    if not st.button("💾 บันทึก Prediction นี้ (สำหรับ Backtest)", width='stretch'):
        return
    # ไม่ใส่ชื่อทีม = ชื่อคู่ซ้ำกันหมด ("Home vs Away") จึงห้ามเซฟทับ
    named = bool(a.match.home_team and a.match.away_team)
    new_id, was_updated = db.save_prediction(record, overwrite_pending=named)
    if new_id is None:
        return
    if was_updated:
        st.success(f"♻️ พบคู่นี้อยู่แล้ว (ยังไม่กรอกผล) — เซฟทับข้อมูลเดิมแล้ว (id={new_id}) "
                   f"· ดูที่ tab 📝 PREDICTIONS LOG")
    else:
        st.success(f"✅ บันทึก Prediction ใหม่ลงฐานข้อมูลแล้ว (id={new_id}) — "
                   f"ดูที่ tab 📝 PREDICTIONS LOG เพื่อกรอกผลภายหลัง")
