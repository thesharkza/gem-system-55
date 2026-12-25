# GEM 5.0 — Stat-vs-Market

แอพ Streamlit วิเคราะห์ราคาบอล (1X2 / Asian Handicap / Over-Under) เทียบกับสถิติ 5 นัดหลังสุด
แล้วบันทึกทุกคู่ลง Supabase เพื่อ backtest

## เริ่มใช้งาน

```bash
pip install -r requirements.txt
streamlit run app.py
```

ตั้งค่าใน `.streamlit/secrets.toml` (ห้าม commit) หรือหน้า Secrets ของ Streamlit Cloud:

```toml
SUPABASE_URL = "..."
SUPABASE_KEY = "..."
```

สร้างตารางด้วย `supabase schema.sql` ใน Supabase SQL Editor

## โครงสร้าง

| ไฟล์ | หน้าที่ |
|---|---|
| `app.py` | ประกอบ sidebar + 6 tab |
| `gem/config.py` | เกณฑ์และค่าคงที่ทั้งหมด — **ปรับเกณฑ์ที่นี่** |
| `gem/odds.py` | อ่านข้อความราคา, แปลงราคา, ถอดค่าน้ำ |
| `gem/engine.py` | Dixon-Coles, Auto-Fit λ, P(cover) |
| `gem/gates.py`, `gem/gate5.py` | Gate 1-4 + ขนาดเงิน, Gate 5 |
| `gem/analysis.py` | `analyze()` → `decide()` → `to_record()` ของ 1 คู่ |
| `gem/signals.py` | ฝั่งที่ลงของแต่ละ record (ยึด PRE-MATCH), สัญญาณเสริม/COMBO |
| `gem/settlement.py` | ตัดสินผล AH/OU และ PnL |
| `gem/paper.py` | โหมดจดผล: กฎที่ล็อกไว้, ราคาปิด, เกณฑ์ผ่าน/ไม่ผ่าน |
| `gem/db.py` | อ่าน/เขียน Supabase (มี cache 60 วินาที) |
| `gem/ui/` | หน้าจอ — 1 ไฟล์ต่อ 1 tab |
| `etl_pipeline.py` | ดึงโปรแกรมแข่งรายวันลงตาราง `daily_matches` (GitHub Actions) |

## โหมดจดผล

เปิดอยู่เป็นค่าเริ่มต้น (สวิตช์ใน sidebar) คู่ที่บันทึกมี `bet_phase = 0` และเงินเดิมพัน 0 ฿ ใช้พิสูจน์กฎ
ข้อเดียวใน `gem/paper.py` กับข้อมูลใหม่ 200 บิล ห้ามแก้กฎระหว่างเก็บ ราคาปิดเก็บเป็น JSON ในคอลัมน์
`notes` จึงไม่ต้องแก้ตาราง ผ่านเมื่อ CLV มากกว่า 0 ชัดเจน (ขอบล่างช่วง 95%) และ ROI เป็นบวก

เส้น AH: **บวก = เจ้าบ้านต่อ, ลบ = ทีมเยือนต่อ**

## เทสต์

```bash
pip install pytest
pytest
```

ไม่ต้องมี Supabase — เทสต์ใช้ฐานข้อมูลปลอมในหน่วยความจำ
