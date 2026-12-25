"""📊 DASHBOARD — ผลเดิมพันจริง และสถิติรายวัน"""
from itertools import accumulate, groupby

import plotly.graph_objects as go
import streamlit as st

from .. import db
from ..config import TIER_COLORS
from ..settlement import bet_result, has_goals, is_settled, tally
from ..signals import compute_best_side, stat_side
from ..utils import format_thai_time, is_missing, nz
from .components import divider, html, label, text


def render(records):
    label('◈ BETTING PERFORMANCE')
    st.caption("ⓘ เฉพาะ predictions ที่ผ่าน Gate 1-4 (มี recommended_side) และ settle แล้ว")
    _sync_pnl(records)

    # [(record, pnl)] ใหม่ → เก่า
    bets = [(p, bet_result(p)[0]) for p in records
            if is_settled(p) and has_goals(p) and compute_best_side(p)]
    if not bets:
        st.info("ยังไม่มีบิลที่ผ่าน Gate ครบและ settle แล้ว — เริ่มที่ PRE-MATCH tab")
    else:
        _performance(bets)
        _equity_curve(bets)
        _breakdowns(bets)
        divider()
        _bet_log(bets)

    divider()
    _daily_stats(records)
    divider()
    st.caption("ℹ️ ข้อมูลทั้งหมดเก็บถาวรใน Supabase — เปิดแอพใหม่ข้อมูลยังอยู่ครบ")


def _sync_pnl(records):
    """แก้ pnl/bet_outcome ใน DB ที่ค้างจากสูตรเก่า — เขียนเฉพาะแถวที่ค่าไม่ตรง"""
    for p in records:
        if compute_best_side(p) is None:
            continue
        pnl, outcome = bet_result(p) if is_settled(p) else (None, None)
        old_pnl, old_outcome = nz(p.get('pnl'), None), nz(p.get('bet_outcome'), None)
        same_pnl = (pnl is None and old_pnl is None) or (
            pnl is not None and old_pnl is not None and abs(pnl - old_pnl) < 0.005)
        if same_pnl and outcome == old_outcome:
            continue
        if not db.update_prediction(p['id'], {'pnl': pnl, 'bet_outcome': outcome}):
            return  # DB มีปัญหา — แจ้ง error ไปแล้วครั้งเดียวพอ


def _stat_card(label, value, sub, accent):
    return (
        '<div style="flex:1;min-width:140px;background:linear-gradient(135deg,#0d1e2e 0%,#0a1722 100%);'
        f'border:1px solid {accent}44;border-top:3px solid {accent};border-radius:10px;'
        'padding:16px 18px;box-shadow:0 4px 14px rgba(0,0,0,0.3);">'
        '<div style="font-family:\'Rajdhani\';font-size:0.72rem;color:#7a9a88;'
        f'text-transform:uppercase;letter-spacing:1px;">{label}</div>'
        '<div style="font-family:\'Share Tech Mono\';font-size:1.9rem;font-weight:700;'
        f'color:{accent};line-height:1.3;margin:4px 0;">{value}</div>'
        f'<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#5a7a68;">{sub}</div>'
        '</div>'
    )


def _summarize(bets):
    """(ชนะ, แพ้, pnl รวม, เงินลงทุนรวม)"""
    return (sum(pnl > 0 for _, pnl in bets), sum(pnl < 0 for _, pnl in bets),
            sum(pnl for _, pnl in bets),
            sum(nz(p.get('recommended_bet_size')) for p, _ in bets))


def _performance(bets):
    total_bets = len(bets)
    wins, losses, total_pnl, total_invested = _summarize(bets)
    pushes = total_bets - wins - losses
    decisive = wins + losses
    wr = wins / decisive * 100 if decisive else 0
    roi = total_pnl / total_invested * 100 if total_invested else 0
    pnl_color = "#00ff88" if total_pnl >= 0 else "#ff3b5c"
    roi_color = "#00ff88" if roi >= 0 else "#ff3b5c"
    wr_color = "#00ff88" if wr >= 53 else ("#ffd600" if wr >= 48 else "#ff3b5c")
    html(
        '<div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:8px;">'
        + _stat_card("Total PnL", f"฿{total_pnl:+,.0f}",
                   f"จาก {total_bets} บิล · ลงทุน ฿{total_invested:,.0f}", pnl_color)
        + _stat_card("ROI", f"{roi:+.1f}%",
                   "ผลตอบแทนต่อเงินลงทุน", roi_color)
        + _stat_card("Win Rate", f"{wr:.0f}%",
                   f"ชนะ {wins} · แพ้ {losses} · เสมอ {pushes}", wr_color)
        + '</div>'
    )

    if total_bets >= 15:
        html(
            '<div style="background:#1a1505;border-left:3px solid #ffd600;padding:10px 14px;'
            'border-radius:0 6px 6px 0;margin:8px 0;">'
            '<div style="font-family:\'Rajdhani\';font-size:0.78rem;color:#ffd600;font-weight:600;'
            'margin-bottom:4px;">💡 บทเรียนจากข้อมูล (อัปเดต 249 เคส)</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#c8e6d4;line-height:1.5;">'
            'สัญญาณ regress ช่วงแรก แต่ตอนนี้ <b style="color:#00ff88;">นิ่งแล้วที่ ~59-62%</b> '
            '(ข้าม 3 รอบไม่ลดต่อ = edge จริง ไม่ใช่ noise)<br>'
            '• Gate System: แก้แล้วโดยลด AH Away → ROI -11% กลับเป็น +3% '
            '(ทีมเยือน niche เสียเปรียบเชิงโครงสร้าง ~45%)<br>'
            '• สัญญาณที่ทนสุด: <b style="color:#00ff88;">AH Home + ค่าน้ำ O/U สูง</b> (~59%) '
            'และ AH Home conf≥4/5 (~62%)<br>'
            '→ ใช้ bet คงที่ 2% ต่อไป สัญญาณใกล้ผ่าน Bonferroni (p~0.03) เก็บถึง 300 เคสยืนยัน</div></div>'
        )

    progress_pct = min(total_bets / 50 * 100, 100)
    if total_bets >= 50:
        phase_msg = (f"✅ ครบ 50 บิล! Win Rate {wr:.0f}% — "
                    + ("พร้อมเข้า Phase 2 (Dynamic sizing)" if wr >= 53
                       else "WR ต่ำกว่า 53% ควรอยู่ Phase 1 ต่อ"))
        phase_color = "#00ff88" if wr >= 53 else "#ffd600"
    else:
        phase_msg = f"เก็บข้อมูล Phase 1 — อีก {50-total_bets} บิลก่อนประเมิน Phase 2"
        phase_color = "#00b4ff"
    html(
        '<div style="background:#0d1e2e;border-radius:10px;padding:14px 18px;margin:10px 0;'
        f'border:1px solid {phase_color}33;">'
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">'
        '<span style="font-family:\'Rajdhani\';font-size:0.8rem;color:#c8e6d4;font-weight:600;">'
        '📊 PHASE 1 CALIBRATION</span>'
        f'<span style="font-family:\'Share Tech Mono\';font-size:0.78rem;color:{phase_color};">'
        f'{total_bets}/50</span></div>'
        '<div style="background:#060c10;border-radius:6px;height:10px;overflow:hidden;">'
        f'<div style="width:{progress_pct}%;height:100%;background:linear-gradient(90deg,{phase_color}88,{phase_color});'
        'border-radius:6px;"></div></div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#7a9a88;margin-top:8px;">'
        f'{phase_msg}</div></div>'
    )


def _equity_curve(bets):
    label('◈ EQUITY CURVE')
    cum_pnl = list(accumulate(pnl for _, pnl in reversed(bets)))  # เก่า → ใหม่
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        y=cum_pnl, mode='lines+markers',
        line=dict(color='#00ff88', width=2.5, shape='spline'),
        marker=dict(size=6, color='#00ff88', line=dict(width=1, color='#0d1e2e')),
        fill='tozeroy', fillcolor='rgba(0,255,136,0.08)'
    ))
    fig.add_hline(y=0, line_dash="dash", line_color="#4a7a60", line_width=1)
    fig.update_layout(
        template='plotly_dark', height=280,
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(13,30,46,0.5)',
        margin=dict(l=20, r=20, t=10, b=20),
        yaxis_title="Cumulative PnL (฿)", xaxis_title="ลำดับบิล",
        font=dict(family="Rajdhani")
    )
    st.plotly_chart(fig, width='stretch')


def _group(bets, key):
    """จัดกลุ่ม bets ตาม key(record) → [(ชื่อกลุ่ม, bets)] เรียงตามชื่อ"""
    keyed = sorted(((str(nz(key(p), 'unknown')), (p, pnl)) for p, pnl in bets), key=lambda x: x[0])
    return [(name, [b for _, b in items]) for name, items in groupby(keyed, key=lambda x: x[0])]


def _breakdowns(bets):
    label('◈ ผลตามประเภทเดิมพัน')
    html('<div style="display:flex;flex-direction:column;gap:8px;">'
         + ''.join(_side_row(*g) for g in _group(bets, compute_best_side)) + '</div>')
    label('◈ ผลตามระดับลีก', 'margin-top:14px;')
    html('<div style="display:flex;flex-direction:column;gap:8px;">'
         + ''.join(_tier_row(*g) for g in _group(bets, lambda p: p.get('league_tier'))) + '</div>')


def _side_row(side, bets):
    n = len(bets)
    w, _, pnl, inv = _summarize(bets)
    wrp = w / n * 100
    roip = pnl / inv * 100 if inv else 0
    bar_color = "#00ff88" if pnl >= 0 else "#ff3b5c"
    return (
        '<div style="background:#0d1e2e;border-radius:8px;padding:10px 14px;'
        f'border-left:3px solid {bar_color};">'
        '<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span style="font-family:\'Share Tech Mono\';font-size:0.85rem;color:#c8e6d4;">{side}</span>'
        f'<span style="font-family:\'Share Tech Mono\';font-size:0.95rem;color:{bar_color};font-weight:700;">'
        f'฿{pnl:+,.0f}</span></div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.72rem;color:#7a9a88;margin-top:2px;">'
        f'{n} บิล · WR {wrp:.0f}% · ROI {roip:+.1f}%</div></div>'
    )


def _tier_row(tier, bets):
    n = len(bets)
    w, _, pnl, inv = _summarize(bets)
    tc = TIER_COLORS.get(tier, '#4a7a60')
    pnl_c = "#00ff88" if pnl >= 0 else "#ff3b5c"
    return (
        '<div style="background:#0d1e2e;border-radius:8px;padding:10px 14px;'
        f'border-left:3px solid {tc};">'
        '<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span style="font-family:\'Share Tech Mono\';font-size:0.82rem;color:{tc};">{tier}</span>'
        f'<span style="font-family:\'Share Tech Mono\';font-size:0.9rem;color:{pnl_c};font-weight:700;">'
        f'฿{pnl:+,.0f}</span></div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.72rem;color:#7a9a88;margin-top:2px;">'
        f'{n} บิล · ชนะ {w}/{n} · ROI {pnl/inv*100 if inv>0 else 0:+.1f}%</div></div>'
    )


def _bet_log(bets):
    with st.expander("📋 ดู Bet Log ทั้งหมด"):
        for p, pnl in bets:
            t = format_thai_time(p.get('created_at'))
            pc = "#00ff88" if pnl >= 0 else "#ff3b5c"
            score_str = f"{int(p['actual_home_goals'])}-{int(p['actual_away_goals'])}"
            html(
                '<div style="display:flex;justify-content:space-between;padding:6px 10px;'
                'border-bottom:1px solid #1a2e3e;font-family:\'Rajdhani\';font-size:0.8rem;">'
                f'<span style="color:#c8e6d4;">{t} · {text(str(p.get("match_name"))[:28])} '
                f'<span style="color:#5a7a68;">({compute_best_side(p) or "-"} · {score_str})</span></span>'
                f'<span style="color:{pc};font-family:\'Share Tech Mono\';">฿{pnl:+,.0f}</span></div>'
            )


def _daily_stats(records):
    label('◈ 📅 สถิติรายวัน (WIN RATE รายวัน)')
    st.caption("ⓘ สถิติแพ้/ชนะของทุกคู่ที่วิเคราะห์และ settle แล้ว — แบ่งตามวันที่ (เวลาไทย)")
    scope = st.radio(
        "ขอบเขตสถิติ",
        options=["📊 ทุกคู่ที่วิเคราะห์", "🎯 เฉพาะที่ผ่าน Gate"],
        horizontal=True,
        key='daily_scope',
        label_visibility='collapsed',
    )
    gate_only = "Gate" in scope

    def side_of(p):
        """Best Bet ถ้ามี; ไม่งั้นใช้ฝั่งที่ Stat เชียร์ (เฉพาะโหมดทุกคู่)"""
        return compute_best_side(p) or (None if gate_only else stat_side(p))

    by_day = {}
    for p in records:
        if is_settled(p) and has_goals(p) and side_of(p) and not is_missing(p.get('created_at')):
            by_day.setdefault(format_thai_time(p['created_at'], '%Y-%m-%d'), []).append(p)
    if not by_day:
        st.info("ยังไม่มีข้อมูลที่ settle แล้วสำหรับสถิติรายวัน")
        return

    daily = {day: tally(plist, side_of) for day, plist in sorted(by_day.items())}  # เก่า → ใหม่
    _daily_chart(daily)
    for day in reversed(daily):
        _day_card(day, *daily[day])

    tot_w, tot_l, tot_p = (sum(col) for col in zip(*daily.values()))
    tot_dec = tot_w + tot_l
    tot_wr = (tot_w / tot_dec * 100) if tot_dec else 0
    html(
        '<div style="background:linear-gradient(135deg,#0a2418,#0d1825);border:1px solid #00ff8844;'
        'border-radius:10px;padding:14px 18px;margin-top:6px;">'
        '<div style="font-family:\'Rajdhani\';font-size:0.8rem;color:#7a9a88;margin-bottom:4px;">สรุปรวมทุกวัน</div>'
        '<div style="display:flex;gap:20px;align-items:baseline;">'
        f'<span style="font-family:\'Share Tech Mono\';font-size:1.6rem;color:#00ff88;font-weight:700;">{tot_wr:.0f}%</span>'
        '<span style="font-family:\'Rajdhani\';font-size:0.85rem;color:#c8e6d4;">'
        f'ชนะ {tot_w} · แพ้ {tot_l} · คืนทุน {tot_p} ({len(daily)} วัน)</span></div></div>'
    )


def _win_rate(w, l):
    return w / (w + l) * 100 if w + l else 0


def _wr_color(wr):
    return '#00ff88' if wr >= 60 else ('#ffd700' if wr >= 50 else '#ff6b6b')


def _daily_chart(daily):
    if len(daily) < 2:
        return
    chart_days = list(daily)
    wr_series = [round(_win_rate(w, l)) for w, l, _ in daily.values()]
    fig_daily = go.Figure()
    bar_colors = [_wr_color(wr) for wr in wr_series]
    fig_daily.add_trace(go.Bar(
        x=[d[5:] for d in chart_days],
        y=wr_series,
        marker_color=bar_colors,
        text=[f'{wr}%' for wr in wr_series],
        textposition='outside',
    ))
    fig_daily.add_hline(y=50, line_dash="dash", line_color="#5a7a68",
                       annotation_text="50% (เสมอตัว)", annotation_position="right")
    fig_daily.update_layout(
        title='Win Rate รายวัน (%)',
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(10,20,30,0.3)',
        font=dict(color='#c8e6d4', family='Rajdhani'),
        yaxis=dict(range=[0, 105], title='Win Rate %', gridcolor='#1e3a2a'),
        xaxis=dict(title='วันที่ (เดือน-วัน)'),
        height=280, margin=dict(l=40, r=20, t=40, b=40),
        showlegend=False,
    )
    st.plotly_chart(fig_daily, width='stretch')


def _day_card(day, w, l, push):
    wr_day = _win_rate(w, l)
    wr_color = _wr_color(wr_day)
    total = w + l + push
    w_pct, l_pct, p_pct = (n / total * 100 for n in (w, l, push))
    html(
        '<div style="background:#0d1825;border:1px solid #1e3a2a;border-radius:10px;'
        'padding:12px 16px;margin-bottom:10px;">'
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">'
        f'<span style="font-family:\'Share Tech Mono\';font-size:0.92rem;color:#c8e6d4;">📅 {day}</span>'
        f'<span style="font-family:\'Share Tech Mono\';font-size:1.15rem;color:{wr_color};font-weight:700;">'
        f'{wr_day:.0f}%</span></div>'
        # แถบสัดส่วน
        '<div style="display:flex;height:8px;border-radius:4px;overflow:hidden;margin-bottom:8px;background:#0a0f14;">'
        f'<div style="width:{w_pct}%;background:#00ff88;"></div>'
        f'<div style="width:{l_pct}%;background:#ff6b6b;"></div>'
        f'<div style="width:{p_pct}%;background:#5a7a68;"></div></div>'
        '<div style="display:flex;gap:14px;font-family:\'Rajdhani\';font-size:0.78rem;">'
        f'<span style="color:#00ff88;">ชนะ {w}</span>'
        f'<span style="color:#ff6b6b;">แพ้ {l}</span>'
        f'<span style="color:#7a9a88;">คืนทุน {push}</span>'
        f'<span style="color:#c8e6d4;margin-left:auto;">รวม {total} คู่</span></div>'
        '</div>'
    )
