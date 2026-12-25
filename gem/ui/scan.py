"""🎯 COMBO SCAN — คู่ที่รอผลและเข้าสัญญาณเด่น"""
import streamlit as st

from ..settlement import is_settled
from ..signals import bet_side, compute_edge_signals, stat_side
from ..utils import nz
from .components import html, label, text


def render(records):
    label('◈ 🎯 COMBO SCAN — คู่ที่เข้าสัญญาณเด่น')
    st.caption("สแกน predictions ที่ยังไม่จบ (pending) หาคู่ที่เข้า ⭐ COMBO signal — เพื่อหาบิลน่าเล่นเร็วๆ")

    scan_pending = [p for p in records if not is_settled(p)]

    # คัดเฉพาะคู่ที่มี strong combo signal
    combo_hits = []
    for p in scan_pending:
        strong = [s for s in compute_edge_signals(p) if s['status'] == 'strong']
        if strong:
            # ตรวจ Double Opportunity: เข้าทั้ง AH (Home conf หรือ AH combo) + OU Over combo
            has_ah = any(('AH HOME' in s['label'] or 'AH COMBO' in s['label']) for s in strong)
            has_ou = any('OU COMBO' in s['label'] for s in strong)
            is_double = has_ah and has_ou
            combo_hits.append((p, strong, bet_side(p), is_double))

    # เรียง Double Opportunity ขึ้นบนสุด
    combo_hits.sort(key=lambda x: not x[3])
    n_double = sum(1 for h in combo_hits if h[3])

    if not scan_pending:
        st.info("ยังไม่มีคู่ที่รอผล (pending) — วิเคราะห์คู่ใหม่ที่ tab 📋 PRE-MATCH ก่อน")
    elif not combo_hits:
        html(
            '<div style="background:#0d1e2e;border-left:3px solid #7a9a88;padding:14px 18px;'
            'border-radius:0 8px 8px 0;">'
            '<div style="font-family:\'Rajdhani\';font-size:0.9rem;color:#c8e6d4;">'
            f'มี {len(scan_pending)} คู่รอผล แต่ยังไม่มีคู่ไหนเข้า ⭐ COMBO signal</div>'
            '<div style="font-family:\'Rajdhani\';font-size:0.76rem;color:#7a9a88;margin-top:6px;">'
            'COMBO ต้องมี: ค่าน้ำ O/U สูง (>104.8%) + (เยือนฟอร์มแย่ หรือ ทั้งคู่เสียเยอะ)</div></div>'
        )
    else:
        _summary(len(combo_hits), n_double, len(scan_pending))
        for hit in combo_hits:
            _combo_card(*hit)
        html(
            '<div style="background:#1e1505;border-left:3px solid #ff8c00;padding:10px 14px;'
            'border-radius:0 6px 6px 0;margin-top:8px;">'
            '<span style="font-family:\'Rajdhani\';font-size:0.74rem;color:#c8e6d4;">'
            '⚠️ COMBO signals ยังเป็นสัญญาณทดลอง (split-half นิ่งแต่ยังไม่ผ่าน Bonferroni เต็ม) '
            'ใช้ประกอบการตัดสินใจ ไม่ใช่รับประกัน — เก็บข้อมูลเพิ่มเพื่อยืนยัน</span></div>'
        )


def _summary(n_hits, n_double, n_pending):
    # สรุปบนสุด — 2 การ์ด: รวม + double opportunity
    dbl_card = (
        '<div style="flex:1;background:linear-gradient(135deg,#2a1010,#0d1e2e);border:1px solid #ff6b9d55;'
        'border-top:3px solid #ff6b9d;border-radius:10px;padding:14px 18px;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:2rem;color:#ff6b9d;">{n_double}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#c8e6d4;">'
        '⭐⭐ DOUBLE (เล่นได้ทั้ง AH + Over)</div></div>'
    ) if n_double > 0 else ''
    html(
        '<div style="display:flex;gap:10px;margin-bottom:14px;">'
        '<div style="flex:1;background:linear-gradient(135deg,#2a2410,#0d1e2e);border:1px solid #ffd70055;'
        'border-top:3px solid #ffd700;border-radius:10px;padding:14px 18px;">'
        f'<div style="font-family:\'Share Tech Mono\';font-size:2rem;color:#ffd700;">{n_hits}</div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#c8e6d4;">'
        f'คู่ที่เข้า ⭐ COMBO (จาก {n_pending} คู่รอผล)</div></div>'
        f'{dbl_card}</div>'
    )


def _recommendations(p, strong_sigs, best):
    """แปลงสัญญาณเป็นคำแนะนำ [(หัวข้อ, ฝั่ง, WR ในอดีต)]"""
    recs = []
    for s in strong_sigs:
        if 'AH HOME' in s['label']:
            # ⚠️ เช็คว่า AH Home ผ่าน Gate ไหม — ถ้า best_side เป็นฝั่งอื่น ให้เตือน
            if best == 'AH Home':
                recs.append(('AH Home (เจ้าบ้าน)', 'AH Home ✓ ผ่าน Gate', '~57-61%'))
            elif best is not None:
                # signal บอก home แต่ gate บอกฝั่งอื่น → เตือน
                recs.append(('⚠️ AH Home (signal) ขัดกับ Gate',
                            f'Gate แนะนำ {best} — เชื่อ Gate ก่อน', 'ดู LOG'))
            else:
                # PRE-MATCH ไม่ให้ลง — signal เป็นข้อมูลเสริมล้วน
                recs.append(('AH Home (signal เท่านั้น)', 'AH Home — PRE-MATCH ไม่ได้ให้ลง', '~57-61%'))
        elif 'AH COMBO' in s['label']:
            title = 'AH ตาม Stat' if best else 'AH ตาม Stat (signal เท่านั้น)'
            recs.append((title, best or stat_side(p), '~61%'))
        elif 'OU COMBO' in s['label']:
            recs.append(('Total Goals', 'OU Over (สูง)', '~58%'))

    return recs


def _combo_card(p, strong_sigs, best, is_double):
    match = text(p.get('match_name'))
    league = text(p.get('league'))
    tier = p.get('league_tier', '-')

    recs = _recommendations(p, strong_sigs, best)
    rec_html = ""
    for rtype, rside, rwr in recs:
        rec_html += (
            '<div style="display:flex;justify-content:space-between;align-items:center;'
            'background:#0a1520;border-radius:6px;padding:8px 12px;margin:4px 0;">'
            '<span style="font-family:\'Rajdhani\';font-size:0.82rem;color:#ffd700;font-weight:600;">'
            f'💡 {rtype}: <span style="color:#00ff88;">{rside}</span></span>'
            '<span style="font-family:\'Share Tech Mono\';font-size:0.76rem;color:#7a9a88;">'
            f'อดีต WR {rwr}</span></div>'
        )

    # ค่าประกอบ
    ou_or = nz(p.get('ou_overround'))
    away_wr = nz(p.get('away_wr_5g'))
    ah_or = nz(p.get('ah_overround'))

    sig_labels = " · ".join(s['label'].replace('⭐ ', '') for s in strong_sigs)

    # การ์ด double opportunity = สีชมพู-ทอง + badge
    if is_double:
        card_border = "#ff6b9d"
        card_bg = "linear-gradient(135deg,#2a1010,#1a1505)"
        title_color = "#ff6b9d"
        badge = ('<span style="background:#ff6b9d;color:#0a0a0a;font-family:\'Share Tech Mono\';'
                'font-size:0.62rem;font-weight:800;padding:2px 8px;border-radius:10px;'
                'margin-left:8px;">⭐⭐ DOUBLE</span>')
    else:
        card_border = "#ffd700"
        card_bg = "linear-gradient(135deg,#1a1505,#0d1e2e)"
        title_color = "#ffd700"
        badge = ""

    html(
        f'<div style="background:{card_bg};'
        f'border:1px solid {card_border}44;border-left:4px solid {card_border};border-radius:10px;'
        'padding:14px 18px;margin-bottom:12px;">'
        '<div style="display:flex;justify-content:space-between;align-items:start;">'
        f'<div style="font-family:\'Exo 2\';font-weight:800;font-size:1.05rem;color:{title_color};">'
        f'⭐ {match}{badge}</div></div>'
        '<div style="font-family:\'Rajdhani\';font-size:0.74rem;color:#7a9a88;margin-bottom:8px;">'
        f'🏆 {league} [{tier}]</div>'
        f'{rec_html}'
        '<div style="font-family:\'Share Tech Mono\';font-size:0.7rem;color:#5a7a68;'
        'margin-top:8px;border-top:1px solid #2a3a2a;padding-top:6px;">'
        f'สัญญาณ: {sig_labels}<br>'
        f'ค่าน้ำ O/U {ou_or:.1f}% · เยือนฟอร์ม {away_wr*100:.0f}% · ค่าน้ำ AH {ah_or:.1f}%</div>'
        '</div>'
    )
