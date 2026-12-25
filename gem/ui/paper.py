"""📓 จดผล — ติดตามกฎที่ล็อกไว้โดยไม่ลงเงินจริง"""
import streamlit as st

from .. import db
from ..paper import (
    RULE_LABEL, TARGET_BILLS, build_report, closing_updates, closing_value, get_closing, is_paper,
    make_closing, unit_return,
)
from ..utils import format_thai_time, nz
from .components import GREEN, RED, YELLOW, divider, html, label

STATUS = {
    'collecting': (YELLOW, "⏳ กำลังเก็บข้อมูล — ยังสรุปไม่ได้"),
    'passed': (GREEN, "✅ ผ่านรอบคัดกรอง — ได้ราคาดีกว่าราคาปิด และ ROI เป็นบวก"),
    'failed': (RED, "🛑 ไม่ผ่าน — กฎนี้ยังไม่มีหลักฐานว่าได้เปรียบตลาด ไม่ควรลงเงินจริง"),
}


def render(records):
    label('◈ 📓 จดผล (ไม่ลงเงินจริง)')
    st.caption(f"กฎที่ล็อกไว้: **{RULE_LABEL}** · นับเฉพาะคู่ที่บันทึกในโหมดจดผล "
               "· บันทึกทุกคู่ก่อนเริ่มแข่ง ไม่เลือกเฉพาะคู่ที่ชอบ")
    report = build_report(records)
    _summary(report)
    if not report.bills:
        saved = sum(map(is_paper, records))
        st.info(f"ยังไม่มีคู่ที่เข้ากฎ (จดไว้แล้ว {saved} คู่) — วิเคราะห์และบันทึกที่ PRE-MATCH")
        return
    divider()
    _closing_form(report.bills)
    divider()
    _bill_table(report.bills)


def _percent(e):
    if e is None:
        return "-", "ยังไม่มีข้อมูล"
    if e.n < 2:
        return f"{e.mean:+.1%}", "1 บิล"
    return f"{e.mean:+.1%}", f"{e.n} บิล · ช่วง 95%: {e.low:+.1%} ถึง {e.high:+.1%}"


def _summary(report):
    color, message = STATUS[report.status]
    html(f'<div style="border-left:3px solid {color};background:#0d1e2e;padding:10px 14px;'
         f'border-radius:0 6px 6px 0;margin-bottom:10px;color:{color};">{message}</div>')
    st.progress(min(report.complete / TARGET_BILLS, 1.0),
                text=f"ครบทั้งผลและราคาปิด {report.complete}/{TARGET_BILLS} บิล")
    clv, clv_note = _percent(report.clv)
    roi, roi_note = _percent(report.roi)
    win, lose, push = report.outcomes
    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("เทียบราคาปิด (CLV)", clv, help="กำไรคาดหวังของราคาที่ได้ "
                  "เมื่อเทียบกับราคาปิดที่ถอดค่าน้ำแล้ว — ต้องมากกว่า 0")
        st.caption(clv_note)
    with c2:
        st.metric("ROI (ลงเท่ากันทุกบิล)", roi)
        st.caption(roi_note)
    with c3:
        st.metric("ชนะ-แพ้-คืนทุน", f"{win}-{lose}-{push}")
        st.caption(f"เข้ากฎทั้งหมด {len(report.bills)} บิล")


def _closing_form(bills):
    label('◈ ราคาปิดก่อนแข่ง')
    # ที่ยังไม่มีราคาปิดขึ้นก่อน
    by_id = {p['id']: p for p in sorted(bills, key=lambda p: get_closing(p) is not None)}
    missing = sum(get_closing(p) is None for p in bills)
    st.caption(f"รอราคาปิด {missing} บิล · ใช้ราคา AH ล่าสุดก่อนเขี่ยบอล จากเว็บเดียวกับที่ใช้วิเคราะห์")

    def title(record_id):
        p = by_id[record_id]
        mark = "⏳" if get_closing(p) is None else "✅"
        return f"{mark} {format_thai_time(p.get('created_at'))} | {nz(p.get('match_name'), '-')}"

    picked = st.selectbox("เลือกคู่", list(by_id), format_func=title, key='closing_pick')
    p = by_id[picked]
    old = get_closing(p)
    st.caption(f"ราคาที่ได้: เส้น {nz(p.get('ah_line')):+.2f} · เจ้าบ้าน {nz(p.get('ah_home_odds')):.2f} "
               f"· เยือน {nz(p.get('ah_away_odds')):.2f}")
    c1, c2, c3 = st.columns(3)
    line = c1.number_input("เส้นปิด (+ เจ้าบ้านต่อ / - เจ้าบ้านรอง)", -6.0, 6.0,
                           old.line if old else float(nz(p.get('ah_line'))), 0.25, key=f'cl_line_{picked}')
    home = c2.number_input("ราคาปิดเจ้าบ้าน", 0.0, 20.0, old.home_odds if old else 0.0, 0.01,
                           key=f'cl_home_{picked}', help="ใส่แบบ 0.90 หรือ 1.90 ก็ได้")
    away = c3.number_input("ราคาปิดทีมเยือน", 0.0, 20.0, old.away_odds if old else 0.0, 0.01,
                           key=f'cl_away_{picked}')
    if not st.button("💾 บันทึกราคาปิด", key=f'cl_save_{picked}', width='stretch'):
        return
    closing = make_closing(line, home, away)
    if not (closing.is_valid and float(line * 4).is_integer()):
        st.warning("⚠️ ราคาไม่สมเหตุสมผล — ตรวจราคาทั้งสองฝั่งและเส้น (ทีละ 0.25)")
    elif db.update_prediction(picked, closing_updates(p, closing)):
        st.rerun()


def _bill_table(bills):
    label('◈ บิลที่เข้ากฎ')

    def show(value):
        return "⏳" if value is None else f"{value:+.1%}"

    rows = []
    for p in bills:
        closing = get_closing(p)
        rows.append({
            "เวลา": format_thai_time(p.get('created_at')),
            "คู่": str(nz(p.get('match_name'), '-')),
            "ราคาที่ได้": f"{nz(p.get('ah_line')):+.2f} @ {nz(p.get('ah_home_odds')):.2f}",
            "ราคาปิด": f"{closing.line:+.2f} @ {closing.home_odds:.2f}" if closing else "⏳",
            "CLV": show(closing_value(p)),
            "สกอร์": str(nz(p.get('actual_score'), '⏳')),
            "กำไรต่อหน่วย": show(unit_return(p)),
        })
    st.dataframe(rows, width='stretch', hide_index=True)
