"""ชั้นเข้าถึง Supabase — ที่เดียวที่คุยกับฐานข้อมูล"""
import pandas as pd
import streamlit as st
from supabase import create_client

from .config import DB_TABLE

PAGE_SIZE = 1000  # Supabase คืนสูงสุด 1000 แถวต่อ request
CACHE_TTL = 60    # วินาที — เผื่อมีการแก้ข้อมูลจากนอกแอพ

TEXT_COLUMNS = {
    'created_at', 'match_name', 'league', 'league_tier', 'home_rank', 'away_rank',
    'gate5_signals', 'recommended_side', 'actual_result', 'actual_score',
    'wl_winner', 'goals_winner', 'bet_outcome', 'notes',
}
BOOL_COLUMNS = {
    'all_gates_pass', 'extreme_wr_flag', 'ranking_agrees', 'auto_fit_used', 'auto_fit_converged',
}


@st.cache_resource
def _client():
    try:
        return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])
    except Exception:
        return None


def _table():
    client = _client()
    if client is None:
        raise ConnectionError("เชื่อมต่อ Supabase ไม่ได้ — ตรวจ secrets (SUPABASE_URL, SUPABASE_KEY)")
    return client.table(DB_TABLE)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _fetch_all():
    rows = []
    while True:
        page = (_table().select("*")
                .order("created_at", desc=True).order("id", desc=True)
                .range(len(rows), len(rows) + PAGE_SIZE - 1).execute().data) or []
        rows += page
        if len(page) < PAGE_SIZE:
            return rows


def load_predictions():
    """predictions ทั้งหมด (list ของ dict) เรียงใหม่สุดก่อน — [] ถ้าโหลดไม่ได้"""
    try:
        rows = _fetch_all()
    except Exception as e:
        st.error(f"⚠️ โหลดข้อมูลจากฐานข้อมูลไม่สำเร็จ: {e}")
        return []
    if not rows:
        return []
    df = pd.DataFrame(rows)
    for col in df.columns:
        if col not in TEXT_COLUMNS and col not in BOOL_COLUMNS and col != 'id':
            df[col] = pd.to_numeric(df[col], errors='coerce')
    return df.to_dict('records')


def _write(action, error_label):
    """รันคำสั่งเขียน แล้วล้าง cache — คืน response หรือ None ถ้าพัง"""
    try:
        response = action()
    except Exception as e:
        st.error(f"⚠️ {error_label}: {e}")
        return None
    _fetch_all.clear()
    return response


def save_prediction(record, overwrite_pending=True):
    """บันทึก prediction — คืน (id, was_updated)

    overwrite_pending: ถ้ามีคู่ชื่อเดียวกันที่ยังไม่มีผล ให้เซฟทับแทนการสร้างใหม่"""
    def action():
        pending = overwrite_pending and (_table().select("id").eq("match_name", record['match_name'])
                                         .is_("actual_result", "null").limit(1).execute().data)
        if pending:
            row_id = pending[0]['id']
            payload = {'pnl': None, 'bet_outcome': None, **record}
            _table().update(payload).eq("id", row_id).execute()
            return row_id, True
        return _table().insert(record).execute().data[0]['id'], False

    return _write(action, "บันทึกลงฐานข้อมูลไม่สำเร็จ") or (None, False)


def update_prediction(record_id, updates):
    return _write(lambda: _table().update(updates).eq("id", record_id).execute(),
                  "อัปเดตผลไม่สำเร็จ") is not None


def delete_prediction(record_id):
    return _write(lambda: _table().delete().eq("id", record_id).execute(),
                  "ลบ record ไม่สำเร็จ") is not None


def delete_all_predictions():
    return _write(lambda: _table().delete().neq("id", 0).execute(),
                  "ลบข้อมูลไม่สำเร็จ") is not None
