"""GEM 5.0 — Stat-vs-Market Edition

จุดเริ่มของแอพ Streamlit: ประกอบ sidebar + 6 tab เข้าด้วยกัน
ตรรกะการคำนวณอยู่ใน gem/ ส่วนหน้าจอแต่ละ tab อยู่ใน gem/ui/
"""
import streamlit as st

from gem import db
from gem.ui import backtest, dashboard, log, paper, prematch, scan, sidebar, theme
from gem.ui.components import html

st.set_page_config(
    page_title="GEM 5.0 — Stat-vs-Market Edition",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)
theme.apply()
with st.sidebar:
    settings = sidebar.render()

html(
    '<div style="display:flex;align-items:center;gap:12px;margin-bottom:4px;">'
    '<span style="font-family:\'Exo 2\';font-weight:800;font-size:1.6rem;color:#e8f5ee;">'
    '🎯 GEM 5.0 — Stat-vs-Market</span></div>'
    '<div style="font-family:\'Rajdhani\';font-size:0.85rem;color:#4a7a60;margin-bottom:16px;">'
    'Win Rate First · 5-Gate Filter · Every Prediction Logged for Backtest</div>'
)

tab_pre, tab_scan, tab_log, tab_paper, tab_backtest, tab_dash = st.tabs(
    ["📋 PRE-MATCH", "🎯 COMBO SCAN", "📝 PREDICTIONS LOG", "📓 จดผล", "🧪 BACKTEST LAB", "📊 DASHBOARD"]
)

with tab_pre:
    prematch.render(settings)  # อาจบันทึกคู่ใหม่ จึงต้องมาก่อนโหลดข้อมูล

records = db.load_predictions()

with tab_scan:
    scan.render(records)
with tab_log:
    log.render(records)
with tab_paper:
    paper.render(records)
with tab_backtest:
    backtest.render(records)
with tab_dash:
    dashboard.render(records)
