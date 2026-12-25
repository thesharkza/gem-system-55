"""ตัวช่วยเล็กๆ ที่ใช้ร่วมกันทั้งระบบ"""
import pandas as pd

THAI_TZ = "Asia/Bangkok"


def is_missing(v):
    """True ถ้าเป็น None/NaN/NaT (ค่า NULL จาก DB กลายเป็น NaN หลังผ่าน DataFrame)"""
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def nz(v, default=0):
    """แปลง None/NaN เป็น default (ใช้ `v or 0` ไม่ได้ เพราะ NaN เป็น truthy)"""
    return default if is_missing(v) else v


def to_thai_time(value):
    """แปลง timestamp (DB เก็บเป็น UTC) เป็นเวลาไทย — คืน NaT ถ้าอ่านไม่ได้"""
    ts = pd.to_datetime(value, utc=True, errors='coerce')
    return ts if pd.isna(ts) else ts.tz_convert(THAI_TZ)


def format_thai_time(value, fmt="%d/%m %H:%M"):
    ts = to_thai_time(value)
    return "-" if pd.isna(ts) else ts.strftime(fmt)
