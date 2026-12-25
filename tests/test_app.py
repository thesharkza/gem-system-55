"""เทสต์ทั้งแอพผ่าน Streamlit AppTest โดยใช้ Supabase ปลอมในหน่วยความจำ"""
import copy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from conftest import ROOT
from gem.analysis import analyze, decide, to_record
from gem.settlement import CLEARED_RESULT, result_updates
from test_core import make_match


class FakeQuery:
    def __init__(self, db):
        self.db, self.filters, self.op, self.payload = db, [], None, None
        self.orders, self.window = [], slice(None)

    def select(self, *_):
        self.op = 'select'
        return self

    def insert(self, payload):
        self.op, self.payload = 'insert', payload
        return self

    def update(self, payload):
        self.op, self.payload = 'update', payload
        return self

    def delete(self):
        self.op = 'delete'
        return self

    def eq(self, key, value):
        self.filters.append(lambda r: r[key] == value)
        return self

    def neq(self, key, value):
        self.filters.append(lambda r: r[key] != value)
        return self

    def is_(self, key, _null):
        return self.eq(key, None)

    def order(self, key, desc=False):
        self.orders.append((key, desc))
        return self

    def range(self, start, end):
        self.window = slice(start, end + 1)
        return self

    def limit(self, n):
        self.window = slice(n)
        return self

    def execute(self):
        self.db.calls.append(self.op)
        rows = [r for r in self.db.rows if all(f(r) for f in self.filters)]
        if self.op == 'insert':
            rows = [self.db.add(self.payload)]
        elif self.op == 'update':
            for r in rows:
                r.update(self.payload)
        elif self.op == 'delete':
            self.db.rows = [r for r in self.db.rows if r not in rows]
        for key, desc in reversed(self.orders):
            rows = sorted(rows, key=lambda r: r[key], reverse=desc)
        return SimpleNamespace(data=copy.deepcopy(rows[self.window][:1000]))


class FakeDB:
    def __init__(self):
        self.rows, self.calls = [], []

    def table(self, _name):
        return FakeQuery(self)

    def add(self, payload, **kw):
        row = {**CLEARED_RESULT, **payload, 'id': len(self.rows) + 1,
               'created_at': datetime.now(timezone.utc).isoformat(), **kw}
        self.rows.append(row)
        return row


@pytest.fixture
def db(monkeypatch):
    fake = FakeDB()
    monkeypatch.setattr('supabase.create_client', lambda *_: fake)
    monkeypatch.setattr('gem.db.create_client', lambda *_: fake)
    st.cache_data.clear()
    st.cache_resource.clear()
    return fake


@pytest.fixture
def app(db):
    at = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=60)
    at.secrets['SUPABASE_URL'] = at.secrets['SUPABASE_KEY'] = 'x'
    return at


def seed(db, n, settled=True):
    a = analyze(make_match((3, 1, 1, 9, 4), (2, 0, 3, 4, 8), ah_home_odds=.87, ah_away_odds=.96,
                           ou_over_odds=.90, ou_under_odds=.90))
    rec = to_record(a, decide(a, 30000), 30000, 1)
    now = datetime.now(timezone.utc)
    for i in range(n):
        result = result_updates(rec, *((2, 0) if i % 2 else (0, 1))) if settled else {}
        db.add({**rec, **result, 'match_name': f"M{i}"},
               created_at=(now - timedelta(hours=n - i)).isoformat())


def ok(at):
    assert not at.exception, at.exception[0].value
    assert not at.error, at.error[0].value
    return at


def test_empty_db(app):
    ok(app.run())
    assert app.sidebar.number_input(key='bankroll').value == 30000


def test_all_tabs_render_and_rerun_without_db_calls(app, db):
    """บั๊กเดิม: ทุกคลิกโหลดข้อมูล 5 รอบ และเขียน PnL กลับทุกแถว"""
    seed(db, 6)
    seed(db, 1, settled=False)
    ok(app.run())
    assert db.calls == ['select']
    app.radio(key='settled_time_filter').set_value('all')
    ok(app.run())
    assert db.calls == ['select']


def test_loads_more_than_1000_rows(app, db):
    seed(db, 1)
    db.rows = [{**db.rows[0], 'id': i} for i in range(1, 1202)]
    ok(app.run())
    assert any('SETTLED — มีผลแล้ว (1201 คู่)' in m.value for m in app.markdown)


def test_stale_pnl_is_repaired_once(app, db):
    seed(db, 2)
    correct = db.rows[0]['pnl']
    db.rows[0]['pnl'] = 12345
    ok(app.run())
    assert db.rows[0]['pnl'] == correct
    assert db.calls.count('update') == 1


def test_gate5_skipped_match_is_not_a_bet(app, db):
    """บั๊กเดิม: LOG บอกให้ลงคู่ที่ Gate 5 สั่งข้าม และ DASHBOARD นับเป็นบิล ฿0"""
    seed(db, 1)
    a = analyze(make_match((3, 1, 1, 9, 4), (2, 1, 2, 4, 8)))
    d = decide(a, 30000)
    assert d.status == 'gate5_skip'
    rec = to_record(a, d, 30000, 1)
    db.add({**rec, **result_updates(rec, 0, 1), 'pnl': 0.0, 'bet_outcome': 'loss'})
    ok(app.run())
    app.radio(key='settled_time_filter').set_value('all')
    ok(app.run())
    page = ' '.join(m.value for m in app.markdown)
    assert page.count('✅ ลงฝั่งนี้') == 1 and 'ข้ามคู่นี้ — ตามคำตัดสินของ PRE-MATCH' in page
    assert 'จาก 1 บิล' in page
    assert db.rows[1]['pnl'] is None and db.rows[1]['bet_outcome'] is None


def test_equity_curve_runs_oldest_to_newest(app, db):
    seed(db, 3)  # เก่า → ใหม่: แพ้, ชนะ, แพ้
    ok(app.run())
    curve = next(e for e in app.get('plotly_chart') if 'lines+markers' in e.proto.spec)
    assert '"y":[-600' in curve.proto.spec.replace(' ', '')


def test_save_overwrite_settle_unsettle_delete(app, db):
    ok(app.run())
    app.toggle(key='paper_mode').set_value(False)
    values = dict(home_team_val="A", away_team_val="B", h1x2_val=2.28, d1x2_val=3.8, a1x2_val=2.87,
                  hdp_h_w_val=.87, hdp_a_w_val=.96, _ou_line_str="2.25", ou_over_w_val=.9, ou_under_w_val=.9,
                  stats_home_w=3, stats_home_d=1, stats_home_l=1, stats_home_gf=9, stats_home_ga=4,
                  stats_away_w=2, stats_away_l=3, stats_away_gf=4, stats_away_ga=8)
    for key, value in values.items():
        app.session_state[key] = value
    ok(app.run())

    def click(match):
        next(b for b in app.button if match in (b.key or '') + b.label).click()
        ok(app.run())

    click('บันทึก Prediction')
    click('บันทึก Prediction')  # คู่เดิมที่ยังไม่มีผล → ทับ ไม่สร้างใหม่
    assert [r['match_name'] for r in db.rows] == ['A vs B']
    assert db.rows[0]['recommended_side'] == 'AH Home'

    app.number_input(key='hg_1').set_value(2)
    click('settle_1')
    assert (db.rows[0]['actual_score'], db.rows[0]['bet_outcome']) == ('2-0', 'win')
    assert db.rows[0]['pnl'] == pytest.approx(600 * .87)

    app.radio(key='settled_time_filter').set_value('all')
    ok(app.run())
    click('unsettle_1')
    click('unsettle_1_yes')
    assert db.rows[0]['actual_result'] is None and db.rows[0]['pnl'] is None

    click('del_1')
    click('del_1_yes')
    assert db.rows == []


def test_paper_mode_records_without_money(app, db):
    seed(db, 1)  # บิลจริงเดิม
    ok(app.run())
    values = dict(home_team_val="A", away_team_val="B", h1x2_val=2.28, d1x2_val=3.8, a1x2_val=2.87,
                  hdp_h_w_val=.87, hdp_a_w_val=.96, _ou_line_str="2.25", ou_over_w_val=.9, ou_under_w_val=.9,
                  stats_home_w=3, stats_home_d=1, stats_home_l=1, stats_home_gf=9, stats_home_ga=4,
                  stats_away_w=2, stats_away_l=3, stats_away_gf=4, stats_away_ga=8)
    for key, value in values.items():
        app.session_state[key] = value
    ok(app.run())

    def page():
        return ' '.join(m.value for m in app.markdown)

    def click(match):
        next(b for b in app.button if match in (b.key or '') + b.label).click()
        ok(app.run())

    assert 'ไม่ลงเงินจริง' in page() and '💰 แนะนำลง' not in page()
    click('บันทึก Prediction')
    row = db.rows[1]
    assert (row['bet_phase'], row['recommended_bet_size'], row['recommended_side']) == (0, 0, 'AH Home')

    app.number_input(key='hg_2').set_value(2)
    click('settle_2')
    assert row['bet_outcome'] == 'win' and row['pnl'] == 0
    assert 'จาก 1 บิล' in page()  # DASHBOARD ไม่นับคู่ที่จดผล

    click('cl_save_2')  # ยังไม่กรอกราคา → ไม่บันทึก
    assert app.warning and not row.get('notes')
    app.number_input(key='cl_home_2').set_value(.80)
    app.number_input(key='cl_away_2').set_value(1.04)
    click('cl_save_2')
    assert '"home": 1.8' in row['notes']
    metrics = {m.label: m.value for m in app.metric}
    assert metrics['ROI (ลงเท่ากันทุกบิล)'] == '+87.0%'
    assert metrics['เทียบราคาปิด (CLV)'] == '-0.5%'  # 1.87 เทียบราคายุติธรรม 1.88 (เส้น 0 มีคืนทุน)
    updates = db.calls.count('update')
    ok(app.run())
    assert db.calls.count('update') == updates


def test_away_only_match_shows_skip(app):
    ok(app.run())
    values = dict(h1x2_val=2.8, d1x2_val=3.66, a1x2_val=2.38, hdp_h_w_val=.77, hdp_a_w_val=1.08,
                  _ou_line_str="2.25", ou_over_w_val=.8, ou_under_w_val=1.0,
                  stats_home_w=1, stats_home_d=1, stats_home_l=3, stats_away_w=3, stats_away_d=1, stats_away_l=1)
    for key, value in values.items():
        app.session_state[key] = value
    ok(app.run())
    page = ' '.join(m.value for m in app.markdown)
    assert 'เหลือแต่ AH Away' in page and 'SIGNAL VALID' not in page


def test_unnamed_matches_do_not_overwrite_each_other(db, monkeypatch):
    from gem.db import save_prediction
    monkeypatch.setattr(st, "secrets", {"SUPABASE_URL": "x", "SUPABASE_KEY": "x"})
    rec = {'match_name': 'Home vs Away'}
    assert save_prediction(rec, overwrite_pending=False) == (1, False)
    assert save_prediction(rec, overwrite_pending=False) == (2, False)


def test_team_name_is_escaped(app, db):
    seed(db, 1, settled=False)
    db.rows[0]['match_name'] = '<img src=x>'
    ok(app.run())
    assert not any('<img src=x>' in m.value for m in app.markdown)
