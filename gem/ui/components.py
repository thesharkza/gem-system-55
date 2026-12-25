"""ชิ้นส่วน UI ที่ใช้ซ้ำ"""
from html import escape

import streamlit as st

from ..utils import nz

GREEN, RED, ORANGE, YELLOW, BLUE, MUTED = (
    '#00ff88', '#ff3b5c', '#ff8c00', '#ffd600', '#00b4ff', '#4a7a60')


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def label(text, style=""):
    attr = f' style="{style}"' if style else ''
    html(f'<div class="gem-label"{attr}>{text}</div>')


def divider():
    html('<div class="gem-divider"></div>')


def text(value, default='-'):
    """ข้อความจากผู้ใช้ (ชื่อทีม/ลีก) ที่ปลอดภัยสำหรับแทรกใน HTML"""
    return escape(str(nz(value, None) or default), quote=False)
