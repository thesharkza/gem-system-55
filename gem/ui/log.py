"""📝 PREDICTIONS LOG — ดูรายละเอียด, กรอกผล, ยกเลิกผล, ลบ"""
import pandas as pd
import streamlit as st

from .. import db
from ..config import (
    EXCLUDED_SIDES, EXTREME_DIVERGENCE_THRESHOLD, MODERATE_DIVERGENCE_THRESHOLD, SIDES, TIER_COLORS,
)
from ..paper import is_paper
from ..settlement import (
    CLEARED_RESULT, bet_result, has_goals, is_settled, result_updates, settle_record,
    side_odds, tally,
)
from ..signals import bet_side, compute_edge_signals, side_scans, stat_side
from ..utils import format_thai_time, is_missing, nz, to_thai_time
from .components import GREEN, MUTED, ORANGE, RED, YELLOW, divider, html, label, text

SIDE_THAI = {
    'AH Home': 'ต่อ/รอง เจ้าบ้าน (AH Home)', 'AH Away': 'ต่อ/รอง ทีมเยือน (AH Away)',
    'OU Over': 'สูง (Over)', 'OU Under': 'ต่ำ (Under)',
}

# (win_fraction, loss_fraction) → (ข้อความ, สี)
VERIFY_STYLE = {
    (1.0, 0.0): ("✅ ชนะเต็ม", "#00ff88"), (0.5, 0.0): ("🟢 ชนะครึ่ง", "#7dd87d"),
    (0.0, 0.0): ("➖ คืนทุน", "#7a9a88"),
    (0.0, 0.5): ("🔴 แพ้ครึ่ง", "#d87d7d"), (0.0, 1.0): ("❌ แพ้เต็ม", "#ff3b5c"),
}
# outcome → (ไอคอนหัวการ์ด, ข้อความ, สี)
OUTCOME_STYLE = {
    'win': ("✅", "✅ ชนะเต็ม", GREEN), 'half_win': ("🟢½", "🟢 ชนะครึ่ง", GREEN),
    'push': ("➖", "➖ คืนทุน (Push)", MUTED),
    'half_loss': ("🔴½", "🔴 แพ้ครึ่ง", RED), 'loss': ("❌", "❌ แพ้เต็ม", RED),
}
EDGE_COLORS = {'strong': '#ffd700', 'positive': '#00ff88', 'neutral': '#7a9a88', 'caution': '#ff8c00'}
EDGE_ICONS = {'strong': '⭐', 'positive': '🟢', 'neutral': '⚪', 'caution': '🟠'}


def render(records):
    label('◈ PREDICTIONS LOG')
    if not records:
        st.info("ยังไม่มี prediction ที่บันทึกไว้ — ไปที่ PRE-MATCH tab เพื่อวิเคราะห์และบันทึกคู่แรก")
        return

    pending = [p for p in records if not is_settled(p)]
    settled = [p for p in records if is_settled(p)]

    html(
        '<div style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:#ffd600;'
        'border-left:3px solid #ffd600;padding:6px 10px;margin-bottom:8px;">'
        f'⏳ PENDING — รอกรอกผล ({len(pending)} คู่)</div>'
    )
    if not pending:
        st.caption("ไม่มี prediction ที่รอผล")
    for p in pending:
        _card(p, settled=False)

    divider()
    _settled_section(settled)
    divider()
    _delete_all_button()


def _settled_section(settled):
    now = pd.Timestamp.now(tz='UTC')

    def within(days):
        return [p for p in settled
                if now - to_thai_time(p.get('created_at')) <= pd.Timedelta(days=days)]

    groups = {'none': [], '1d': within(1), '3d': within(3), 'all': settled}
    html(
        '<div style="display:flex;align-items:center;gap:10px;margin-bottom:10px;">'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.82rem;color:#00ff88;'
        'border-left:3px solid #00ff88;padding:6px 12px;background:linear-gradient(90deg,#0a2418,transparent);'
        f'border-radius:0 6px 6px 0;">✅ SETTLED — มีผลแล้ว ({len(settled)} คู่)</div></div>'
    )
    # ใช้ค่าคงที่เป็น option (ไม่ใช่ข้อความที่มีจำนวนคู่) ไม่งั้นตัวกรองจะรีเซ็ตทุกครั้งที่จำนวนเปลี่ยน
    picked = st.radio(
        "เลือกช่วงเวลาที่ต้องการแสดง",
        options=list(groups),
        format_func={
            'none': "🔒 ไม่โชว์",
            '1d': f"📅 1 วัน ({len(groups['1d'])})",
            '3d': f"📆 3 วัน ({len(groups['3d'])})",
            'all': f"📚 ทั้งหมด ({len(settled)})",
        }.get,
        horizontal=True,
        key='settled_time_filter',
        label_visibility='collapsed',
    )
    shown = groups[picked]
    if picked == 'none':
        html(
            '<div style="text-align:center;padding:24px 16px;background:#0a1520;'
            'border:1px dashed #2a3a4a;border-radius:10px;margin:8px 0;">'
            '<div style="font-size:1.6rem;margin-bottom:6px;">🔒</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.86rem;color:#7a9a88;">'
            'รายการที่ settle แล้วถูกซ่อนไว้ — เลือกช่วงเวลาด้านบนเพื่อแสดง</div></div>'
        )
    elif not settled:
        st.caption("ยังไม่มี prediction ที่ settle แล้ว")
    elif not shown:
        st.caption("ไม่มีรายการในช่วงเวลาที่เลือก")
    else:
        _mini_stats(shown)
        for p in shown:
            _card(p, settled=True)


def _mini_stats(records):
    w, l, push = tally(records, bet_side)
    wr = w / (w + l) * 100 if w + l else 0
    html(
        '<div style="display:flex;gap:8px;margin-bottom:12px;">'
        '<div style="flex:1;background:#0a1f14;border:1px solid #00ff8833;border-radius:8px;'
        'padding:8px 12px;text-align:center;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:1.3rem;color:#00ff88;">{wr:.0f}%</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.66rem;color:#7a9a88;">Win Rate</div></div>'
        '<div style="flex:1;background:#0d1825;border:1px solid #2a3a4a;border-radius:8px;'
        'padding:8px 12px;text-align:center;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:1.3rem;color:#c8e6d4;">{len(records)}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.66rem;color:#7a9a88;">รายการ</div></div>'
        '<div style="flex:1;background:#0d1825;border:1px solid #2a3a4a;border-radius:8px;'
        'padding:8px 12px;text-align:center;">'
        '<div style="font-family:\'Share Tech Mono\';font-size:1.3rem;color:#c8e6d4;">'
        f'{w}-{l}{f"-{push}" if push else ""}</div>'
        f'<div style="font-family:\'Rajdhani\';font-size:0.66rem;color:#7a9a88;">W-L{"-P" if push else ""}</div></div>'
        '</div>'
    )


def _delete_all_button():
    if st.button("🗑️ ล้าง Predictions Log ทั้งหมด (ลบจากฐานข้อมูลถาวร!)"):
        st.session_state['_confirm_delete_all'] = True
    if st.session_state.get('_confirm_delete_all'):
        st.warning("⚠️ การลบนี้จะลบข้อมูลทั้งหมดในฐานข้อมูลถาวร ไม่สามารถกู้คืนได้")
        yes, no = st.columns(2)
        if yes.button("✅ ยืนยันลบทั้งหมด", type="primary") and db.delete_all_predictions():
            st.session_state['_confirm_delete_all'] = False
            st.rerun()
        if no.button("❌ ยกเลิก"):
            st.session_state['_confirm_delete_all'] = False
            st.rerun()


# ── การ์ดของ 1 คู่ ─────────────────────────────────────────────────────
def _card(p, settled):
    side = bet_side(p)
    with st.expander(f"{format_thai_time(p.get('created_at'))} | {nz(p.get('match_name'), '-')}",
                     expanded=False):
        _overview(p, side, settled)
        _recommendation(p, side, settled)
        _probabilities(p)
        divider()
        _gate_scanner(p, side)
        divider()
        _verdict(p, side)
        _edge_signals(p)
        divider()
        _market_prices(p, side)
        _team_stats(p)
        _math_details(p)
        divider()
        if settled:
            _stat_vs_market(p, side)
            _confirm_button(f"unsettle_{p['id']}", "↩️ ยกเลิกผล (กลับเป็น Pending)",
                            "⚠️ ยกเลิกผลคู่นี้ กลับไปสถานะรอกรอกผล?", "✅ ยืนยัน", "❌ ไม่ยกเลิก",
                            lambda: db.update_prediction(p['id'], CLEARED_RESULT))
        else:
            _settle_form(p)
        divider()
        _confirm_button(f"del_{p['id']}", "🗑️ ยกเลิก/ลบ Log นี้",
                        "⚠️ ยืนยันลบ log นี้ถาวร?", "✅ ลบเลย", "❌ ไม่ลบ",
                        lambda: db.delete_prediction(p['id']))


def _confirm_button(key, title, question, yes, no, action):
    """ปุ่มที่ต้องกดยืนยันอีกครั้งก่อนทำงาน"""
    confirm_key = f"confirm_{key}"
    if not st.session_state.get(confirm_key):
        if st.button(title, key=key, width='stretch'):
            st.session_state[confirm_key] = True
            st.rerun()
        return
    st.warning(question)
    c1, c2 = st.columns(2)
    if c1.button(yes, key=f"{key}_yes", width='stretch', type="primary") and action():
        st.session_state[confirm_key] = False
        st.rerun()
    if c2.button(no, key=f"{key}_no", width='stretch'):
        st.session_state[confirm_key] = False
        st.rerun()


def _divergence_zone(p):
    """(divergence, ชื่อโซน, ป้าย, สี)"""
    div = nz(p.get('divergence_wl'))
    if abs(div) >= EXTREME_DIVERGENCE_THRESHOLD:
        return div, 'EXTREME', "🚨 EXTREME", RED
    if abs(div) >= MODERATE_DIVERGENCE_THRESHOLD:
        return div, 'MODERATE', "⚠️ MODERATE", YELLOW
    return div, 'LOW', "✅ LOW", MUTED


def _overview(p, side, settled):
    tier = text(p.get('league_tier'))
    tier_color = TIER_COLORS.get(tier, MUTED)
    if settled:
        _, outcome = bet_result(p, side)
        icon, _, header_color = OUTCOME_STYLE[outcome or 'push']
        header_right = f"{icon} {text(p.get('actual_score'))}"
    else:
        header_color = GREEN if side else YELLOW
        header_right = "🟢 SIGNAL" if side else "⏳ PENDING"
    html(
        '<div style="display:flex;justify-content:space-between;align-items:center;'
        f'border-left:3px solid {header_color};padding:8px 12px;background:#0d1e2e;'
        'border-radius:0 6px 6px 0;margin-bottom:10px;">'
        '<div>'
        '<div style="font-family:\'Exo 2\';font-weight:700;font-size:1rem;color:#e8f5ee;">'
        f'{text(p.get("match_name"))}</div>'
        f'<div style="font-size:0.75rem;color:{tier_color};">'
        f'🏆 {text(p.get("league"))} [{tier}]</div>'
        '</div>'
        '<div style="text-align:right;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:0.85rem;color:{header_color};">'
        f'{header_right}</div>'
        f'<div style="font-size:0.7rem;color:#4a7a60;">{format_thai_time(p.get("created_at"))}</div>'
        '</div></div>'
    )


def _recommendation(p, side, settled):
    div, _, zone, zone_color = _divergence_zone(p)
    stat_favors = "Home" if div > 0 else "Away"
    if side:
        line = (f"(line {nz(p.get('ah_line')):+.2f})" if side.startswith('AH')
                else f"(line {nz(p.get('ou_line')):.2f})")
        stake = ("ไม่ลงเงินจริง" if is_paper(p)
                 else f"เงินเดิมพัน: <b>฿{nz(p.get('recommended_bet_size')):,.0f}</b>")
        rec_html = (
            '<div style="font-family:\'Exo 2\';font-weight:700;font-size:0.95rem;color:#00ff88;">'
            f'{"📓 จดผล" if is_paper(p) else "💰 แนะนำลง"}: {side} {line}</div>'
            '<div style="font-size:0.8rem;color:#c8e6d4;margin-top:3px;">'
            f'{stake} @ odds {side_odds(p, side):.2f}</div>'
        )
    else:
        rec_html = (
            '<div style="font-family:\'Exo 2\';font-weight:700;font-size:0.95rem;color:#ff8c00;">'
            '🔴 NO SIGNAL — ไม่แนะนำลงบิลนี้</div>'
        )

    result_html = ""
    if settled:
        pnl, outcome = bet_result(p, side)
        if outcome:
            _, outcome_txt, oc_color = OUTCOME_STYLE[outcome]
            pnl_txt = "จดผล" if is_paper(p) else f"฿{pnl:+,.0f}"
        else:
            outcome_txt, oc_color, pnl_txt = "— (ไม่ได้ลงบิล)", MUTED, "-"
        result_html = (
            '<div style="border-top:1px solid #1a3a2a;margin-top:6px;padding-top:6px;">'
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.82rem;color:{oc_color};">'
            f'ผลบิล: {outcome_txt}</span> '
            f'<span style="font-family:\'Share Tech Mono\';font-size:0.82rem;color:{oc_color};'
            f'float:right;">PnL: <b>{pnl_txt}</b></span></div>'
        )

    mismatch_html = ""
    db_side = nz(p.get('recommended_side'), None)
    if db_side and not side:
        mismatch_html = (
            '<div style="background:#2a1a0d;border-radius:5px;padding:6px 10px;margin-top:6px;">'
            '<span style="font-family:\'Rajdhani\';font-size:0.72rem;color:#ff8c00;">'
            f'⚠️ ข้อมูลเก่าบันทึกฝั่งเป็น <b>{db_side}</b> แต่ฝั่งนี้ไม่ผ่าน Gate 1-4 '
            '— ไม่นับเป็นบิล</span></div>'
        )

    html(
        '<div style="background:#060c10;border:1px solid #1a3a2a;border-radius:8px;'
        'padding:10px 14px;margin-bottom:10px;">'
        f'{rec_html}'
        '<div style="border-top:1px solid #1a3a2a;margin-top:6px;padding-top:6px;'
        f'font-family:\'Share Tech Mono\';font-size:0.75rem;color:{zone_color};">'
        f'STAT-DIVERGENCE: {zone} · Δ{div*100:+.0f}% '
        f'<span style="color:#4a7a60;">(Stat เชียร์ {stat_favors} '
        'มากกว่าตลาด)</span></div>'
        f'{result_html}'
        f'{mismatch_html}'
        '</div>'
    )


def _probabilities(p):
    ca, cb, cc = st.columns(3)
    ca.metric("Market P(Home)", f"{nz(p.get('market_p_home'))*100:.0f}%")
    cb.metric("Stat P(Home)", f"{nz(p.get('stat_p_home'))*100:.0f}%",
              delta=f"{nz(p.get('divergence_wl'))*100:+.0f}%", delta_color="off")
    cc.metric("Market P(Away)", f"{nz(p.get('market_p_away'))*100:.0f}%")


def _gate_scanner(p, side):
    label('◈ GATE SCANNER', 'font-size:0.65rem;')
    for col, s in zip(st.columns(4), side_scans(p)):
        c = GREEN if s['qualified'] else MUTED
        star = " ⭐" if s['side'] == side else ""
        col.markdown(
            f'<div style="border:1px solid {c};border-radius:6px;padding:6px 8px;'
            'background:#060c10;text-align:center;">'
            f'<div style="font-family:\'Share Tech Mono\';font-size:0.65rem;color:{c};">'
            f'{s["side"]}{star}</div>'
            f'<div style="font-size:1rem;font-weight:700;color:{c};">{s["wr"]:.0f}%</div>'
            f'<div style="font-size:0.6rem;color:#4a7a60;">{s["gates"]}/4 gates</div>'
            f'<div style="font-size:0.65rem;color:#c8e6d4;">@ {s["odds"]:.2f}</div>'
            f'</div>', unsafe_allow_html=True
        )


def _verdict(p, side):
    """สรุปว่าฝั่งไหนน่าลงที่สุด (ยึดคำตัดสินของ PRE-MATCH)"""
    label('🏆 ข้อสรุป: ฝั่งไหนน่าลงที่สุด', 'font-size:0.65rem;')
    scans = side_scans(p)
    qualified = [s for s in scans if s['qualified']]
    if side:
        best = next(s for s in scans if s['side'] == side)
        _, zone, _, _ = _divergence_zone(p)
        follows_stat = side == stat_side(p)
        note = ""
        if follows_stat and zone == 'MODERATE':
            note = ("<br><span style='color:#ff8c00;'>⚠️ Gate 5: ฝั่งนี้ตรงกับ Stat "
                      "ในโซน Moderate — โซนนี้เกือบ 50/50 ไม่มี edge ชัด</span>")
        elif follows_stat and zone == 'EXTREME':
            note = ("<br><span style='color:#ff3b5c;'>🚨 Gate 5: Divergence สูงมาก "
                      "(ข้อมูลน้อย) — ระวัง</span>")
        if side == 'AH Away':
            note += ("<br><span style='color:#ff8c00;'>⚠️ AH Away: ข้อมูล 236 เคสชี้ว่า"
                     "ทีมเยือนในบอล niche เสียเปรียบเชิงโครงสร้าง (WR ~45%) "
                     "แม้ผ่าน Gate ก็ควรระวัง/ลดเงิน</span>")
        verdict_html = (
            '<div style="background:linear-gradient(135deg,#0a2a18,#0d1e2e);'
            'border:1px solid #00ff8855;border-left:4px solid #00ff88;border-radius:8px;'
            'padding:12px 16px;margin-bottom:8px;">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.05rem;color:#00ff88;">'
            f'{"📓 ฝั่งที่ระบบเลือก (จดผล)" if is_paper(p) else "✅ ลงฝั่งนี้"}: {SIDE_THAI[best["side"]]}</div>'
            '<div style="font-family:\'Share Tech Mono\';font-size:0.8rem;color:#c8e6d4;margin-top:4px;">'
            f'Win Rate {best["wr"]:.0f}% · ผ่าน {best["gates"]}/4 gates · @ {best["odds"]:.2f}'
            f'{note}</div></div>'
        )
        others = sorted((s for s in qualified if s['side'] not in (side, *EXCLUDED_SIDES)),
                        key=lambda s: -s['wr'])
        if others:
            alts = " · ".join(f"{s['side']} ({s['wr']:.0f}%)" for s in others)
            verdict_html += (
                '<div style="font-family:\'Rajdhani\';font-size:0.72rem;color:#7a9a88;'
                f'margin-bottom:8px;">ทางเลือกรอง: {alts}</div>'
            )
    elif qualified:
        names = ", ".join(s['side'] for s in qualified)
        reason = ("ระบบไม่เล่นฝั่งทีมเยือน" if all(s['side'] in EXCLUDED_SIDES for s in qualified)
                  else "Gate 5 สั่งข้าม")
        verdict_html = (
            '<div style="background:#1e1505;border:1px solid #ff8c0055;'
            'border-left:4px solid #ff8c00;border-radius:8px;padding:12px 16px;margin-bottom:8px;">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.05rem;color:#ff8c00;">'
            '🛡️ ข้ามคู่นี้ — ตามคำตัดสินของ PRE-MATCH</div>'
            '<div style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:#c8e6d4;margin-top:4px;">'
            f'{names} ผ่าน Gate 1-4 แต่ PRE-MATCH ไม่ได้ให้ลง ({reason})</div></div>'
        )
    else:
        top = max(scans, key=lambda s: (s['gates'], s['wr']))
        verdict_html = (
            '<div style="background:#1e0d0d;border:1px solid #ff3b5c55;'
            'border-left:4px solid #ff3b5c;border-radius:8px;padding:12px 16px;margin-bottom:8px;">'
            '<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.05rem;color:#ff3b5c;">'
            '🔴 ไม่แนะนำลงคู่นี้ (No Signal)</div>'
            '<div style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:#c8e6d4;margin-top:4px;">'
            'ไม่มีฝั่งไหนผ่านครบ 4 gates + WR≥55%<br>'
            f'ใกล้สุด: {top["side"]} ({top["wr"]:.0f}%, {top["gates"]}/4 gates)</div></div>'
        )
    html(verdict_html)


def _edge_signals(p):
    """สัญญาณเสริม (ทดลอง) — แสดงข้อมูล ไม่บังคับ"""
    edge_signals = compute_edge_signals(p)
    if not edge_signals:
        return
    pos_count = sum(1 for s in edge_signals if s['status'] in ('strong', 'positive'))
    edge_html = (
        '<div style="background:#0a1520;border:1px dashed #2a4a5a;border-radius:8px;'
        'padding:10px 14px;margin-bottom:8px;">'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:#5a8a9a;'
        'margin-bottom:6px;">🧪 สัญญาณเสริม (ทดลอง · ยังไม่ใช้ตัดสินใจอัตโนมัติ) '
        f'· บวก {pos_count}/{len(edge_signals)}</div>'
    )
    for s in edge_signals:
        c = EDGE_COLORS[s['status']]
        edge_html += (
            '<div style="display:flex;align-items:center;gap:8px;margin:3px 0;">'
            f'<span>{EDGE_ICONS[s["status"]]}</span>'
            f'<span style="font-family:\'Rajdhani\';font-size:0.78rem;color:{c};'
            f'font-weight:600;min-width:160px;">{s["label"]}</span>'
            '<span style="font-family:\'Rajdhani\';font-size:0.7rem;color:#5a7a68;">'
            f'{s["detail"]}</span></div>'
        )
    edge_html += '</div>'
    html(edge_html)


def _market_prices(p, side):
    ah_line_v = nz(p.get('ah_line'))
    ah_h_odds = nz(p.get('ah_home_odds'))
    ah_a_odds = nz(p.get('ah_away_odds'))
    ou_line_v = nz(p.get('ou_line'))
    ou_o_odds = nz(p.get('ou_over_odds'))
    ou_u_odds = nz(p.get('ou_under_odds'))
    # แสดง line ในรูปแบบที่อ่านง่าย (+ เจ้าบ้านต่อ / - เจ้าบ้านรอง)
    if ah_line_v > 0:
        ah_line_txt = f"เจ้าบ้านต่อ {abs(ah_line_v):g}"
    elif ah_line_v < 0:
        ah_line_txt = f"เจ้าบ้านรอง {abs(ah_line_v):g}"
    else:
        ah_line_txt = "เสมอ (0)"
    ah_h_hl = "#00ff88" if side == 'AH Home' else "#c8e6d4"
    ah_a_hl = "#00ff88" if side == 'AH Away' else "#c8e6d4"
    ou_o_hl = "#00ff88" if side == 'OU Over' else "#c8e6d4"
    ou_u_hl = "#00ff88" if side == 'OU Under' else "#c8e6d4"

    html(
        '<div style="display:flex;gap:10px;flex-wrap:wrap;">'
        # ASIAN HANDICAP card
        '<div style="flex:1;min-width:160px;background:#0d1e2e;border-radius:8px;'
        'padding:10px 14px;border-top:2px solid #00b4ff;">'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:#00b4ff;'
        'letter-spacing:1px;margin-bottom:6px;">⚖️ ASIAN HANDICAP</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#7a9a88;margin-bottom:6px;">'
        f'{ah_line_txt}</div>'
        '<div style="display:flex;justify-content:space-between;font-family:\'Share Tech Mono\';'
        'font-size:0.82rem;">'
        f'<span style="color:{ah_h_hl};">เจ้าบ้าน {ah_h_odds:.2f}{" ⭐" if side=="AH Home" else ""}</span>'
        f'<span style="color:{ah_a_hl};">เยือน {ah_a_odds:.2f}{" ⭐" if side=="AH Away" else ""}</span>'
        '</div></div>'
        # TOTAL GOALS card
        '<div style="flex:1;min-width:160px;background:#0d1e2e;border-radius:8px;'
        'padding:10px 14px;border-top:2px solid #ff8c00;">'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:#ff8c00;'
        'letter-spacing:1px;margin-bottom:6px;">🥅 TOTAL GOALS (O/U)</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#7a9a88;margin-bottom:6px;">'
        f'เส้น {ou_line_v:g}</div>'
        '<div style="display:flex;justify-content:space-between;font-family:\'Share Tech Mono\';'
        'font-size:0.82rem;">'
        f'<span style="color:{ou_o_hl};">สูง {ou_o_odds:.2f}{" ⭐" if side=="OU Over" else ""}</span>'
        f'<span style="color:{ou_u_hl};">ต่ำ {ou_u_odds:.2f}{" ⭐" if side=="OU Under" else ""}</span>'
        '</div></div>'
        '</div>'
    )
    html('<div style="height:10px;"></div>')
    tg1, tg2 = st.columns(2)
    tg1.metric("Market Total Goals Line", f"{nz(p.get('market_total')):.2f}")
    tg2.metric("Stat Total Goals", f"{nz(p.get('stat_total')):.2f}",
              delta=f"{nz(p.get('divergence_goals')):+.2f}")


def _team_stats(p):
    if is_missing(p.get('home_w')):
        return
    label('◈ STATS (5 นัดล่าสุด)', 'font-size:0.65rem;')
    teams = (('home', '🏠 HOME', GREEN), ('away', '✈️ AWAY', ORANGE))
    for col, (team, title, color) in zip(st.columns(2), teams):
        w, d, l = (int(nz(p.get(f'{team}_{k}'))) for k in 'wdl')
        gf, ga = nz(p.get(f'{team}_gf')), nz(p.get(f'{team}_ga'))
        with col:
            html(
                f'<div style="background:#0d1e2e;border-left:3px solid {color};'
                'padding:8px 10px;border-radius:0 4px 4px 0;">'
                f'<div style="font-size:0.7rem;color:{color};">{title}</div>'
                '<div style="font-size:0.78rem;color:#c8e6d4;">'
                f'WR: <b>{w/5*100:.0f}%</b> ({w}W/{d}D/{l}L)<br>'
                f'Goals: {gf/5:.1f} scored / {ga/5:.1f} conceded<br>'
                f'Rank: #{text(p.get(f"{team}_rank"))}</div></div>'
            )


def _math_details(p):
    if is_missing(p.get('math_lambda_home')):
        return
    with st.expander("🔬 Math Engine Details", expanded=False):
        lh_v = nz(p.get('math_lambda_home'))
        la_v = nz(p.get('math_lambda_away'))
        conv = p.get('auto_fit_converged')
        loss = p.get('auto_fit_loss')
        loss_str = f"{loss:.5f}" if not is_missing(loss) else "N/A"
        slh = nz(p.get("stat_lambda_home"))
        sla = nz(p.get("stat_lambda_away"))
        html(
            '<div style="font-family:\'Share Tech Mono\';font-size:0.72rem;color:#c8e6d4;'
            'background:#0d1e2e;padding:8px 10px;border-radius:4px;">'
            f'λ_home={lh_v:.3f} · λ_away={la_v:.3f}<br>'
            f'Auto-Fit: {"✅ CONVERGED" if conv else "⚠️ DIVERGED"} '
            f'(loss={loss_str})<br>'
            f'Stat λ_h={slh:.2f} · '
            f'Stat λ_a={sla:.2f}</div>'
        )


def _settle_form(p):
    html('<div style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:#ffd600;">'
         '📝 กรอกผลการแข่งขัน</div>')
    c1, c2, c3 = st.columns([2, 2, 3])
    home_goals = c1.number_input("ประตู Home", 0, 20, key=f"hg_{p['id']}")
    away_goals = c2.number_input("ประตู Away", 0, 20, key=f"ag_{p['id']}")
    with c3:
        st.write("")
        st.write("")
        if (st.button("✅ บันทึกผล", key=f"settle_{p['id']}", width='stretch')
                and db.update_prediction(p['id'], result_updates(p, home_goals, away_goals))):
            st.rerun()


def _winner_name(winner):
    return {'market': "Market", 'stat': "Stat"}.get(winner, "เสมอ")


def _stat_vs_market(p, side):
    label('◈ STAT vs MARKET — ใครทำนายแม่นกว่า', 'font-size:0.65rem;')
    r1, r2, r3, r4 = st.columns(4)
    r1.metric("สกอร์จริง", p.get('actual_score', '-'))
    r2.metric("W/L ทายแม่น", _winner_name(p.get('wl_winner')),
              help="ใครทำนายผลแพ้ชนะ (1X2) ใกล้ความจริงกว่า")
    r3.metric("Goals ทายแม่น", _winner_name(p.get('goals_winner')),
              help="ใครทำนายจำนวนประตูรวมใกล้กว่า")
    pnl = p.get('pnl')
    r4.metric("PnL บิลนี้", "-" if is_missing(pnl) else f"฿{pnl:+,.0f}")

    label('🔍 ผลจริงทุกฝั่ง (ตรวจสอบการคำนวณ)', 'font-size:0.65rem;margin-top:8px;')
    if not has_goals(p):
        return
    verify_html = '<div style="display:flex;flex-direction:column;gap:5px;">'
    for name in SIDES:
        res_txt, res_color = VERIFY_STYLE[settle_record(p, name)]
        side_th = SIDE_THAI[name].split(' (AH')[0]
        # ไฮไลต์ฝั่งที่ระบบแนะนำ
        is_rec = (name == side)
        border = "2px solid #00ff88" if is_rec else "1px solid #1a2e3e"
        star = " ⭐" if is_rec else ""
        verify_html += (
            '<div style="display:flex;justify-content:space-between;align-items:center;'
            f'background:#0d1e2e;border:{border};border-radius:6px;padding:6px 12px;">'
            '<span style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:#c8e6d4;">'
            f'{name} <span style="color:#5a7a68;">· {side_th}</span>{star}</span>'
            f'<span style="font-family:\'Rajdhani\';font-size:0.8rem;color:{res_color};'
            f'font-weight:600;">{res_txt}</span></div>'
        )
    verify_html += '</div>'
    html(verify_html)
    st.caption("⭐ = ฝั่งที่ระบบแนะนำ · ใช้ตรวจว่า PnL ด้านบนตรงกับผลฝั่งที่แนะนำไหม")
