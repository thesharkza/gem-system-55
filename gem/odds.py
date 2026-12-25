"""ราคา: อ่านข้อความ/เส้น, แปลงรูปแบบราคา, ถอดค่าน้ำ (devig)"""
import math
import re


def parse_line(s):
    s = str(s).replace(' ', '').replace('+', '')
    neg = '-' in s
    s = s.replace('-', '')
    try:
        if '/' in s:
            a, b = s.split('/')
            val = (float(a) + float(b)) / 2
        else:
            val = float(s)
        return -val if neg else val
    except (ValueError, ZeroDivisionError):
        return 0.0


def parse_match_text(text):
    """
    Parse ข้อความราคาบอลรูปแบบไทย -> dict ของค่าที่ extract ได้
    รูปแบบที่รองรับ:
      [ทีมเหย้า] VS [ทีมเยือน]
      เหย้า X.XX   <- 1X2 home (occurrence ที่ 1)
      เสมอ X.XX
      เยือน X.XX   <- 1X2 away (occurrence ที่ 1)
      เหย้า X.XX   <- AH home odds (occurrence ที่ 2)
      AH [line]    <- เช่น "-0.5/1" หรือ "0.5"
      เยือน X.XX   <- AH away odds (occurrence ที่ 2)
      สูง X.XX     <- OU over odds
      สูง/ต่ำ X.X  <- OU line
      ต่ำ X.XX     <- OU under odds
    คืนค่า dict — key ที่ parse ไม่ได้จะไม่ปรากฏใน dict (เหลือค่าเดิมในฟอร์ม)
    """
    result = {}
    lines = [l.strip() for l in text.strip().split('\n') if l.strip()]

    for line in lines:
        if re.search(r'\bVS\b', line, re.IGNORECASE):
            parts = re.split(r'\s+VS\s+', line, flags=re.IGNORECASE)
            if len(parts) == 2:
                result['home_team'] = parts[0].strip()
                result['away_team'] = parts[1].strip()
            break

    def extract_value(line, keyword):
        # ใช้ regex ที่จับเฉพาะเลขทศนิยมรูปแบบถูกต้อง (มีจุดได้ไม่เกิน 1 จุด)
        m = re.match(rf'^{re.escape(keyword)}\s+(\d+(?:\.\d+)?)\s*$', line)
        if not m:
            return None
        try:
            return float(m.group(1))
        except (ValueError, TypeError):
            return None

    home_count = 0
    away_count = 0

    for line in lines:
        ah_match = re.match(r'^AH\s+(.+)$', line, re.IGNORECASE)
        if ah_match:
            result['ah_line_raw'] = ah_match.group(1).strip()
            continue

        ou_line_match = re.match(r'^สูง\s*/\s*ต่ำ\s+([\d./]+)\s*$', line)
        if ou_line_match:
            # รองรับเส้นควบ เช่น "2.5/3" → 2.75 (ใช้ parse_line เหมือน AH)
            result['ou_line_raw'] = parse_line(ou_line_match.group(1))
            continue

        v = extract_value(line, 'เหย้า')
        if v is not None:
            home_count += 1
            if home_count == 1:
                result['h1x2'] = v
            elif home_count == 2:
                result['ah_home_odds'] = v
            continue

        v = extract_value(line, 'เสมอ')
        if v is not None:
            result['d1x2'] = v
            continue

        v = extract_value(line, 'เยือน')
        if v is not None:
            away_count += 1
            if away_count == 1:
                result['a1x2'] = v
            elif away_count == 2:
                result['ah_away_odds'] = v
            continue

        v = extract_value(line, 'สูง')
        if v is not None:
            result['ou_over_odds'] = v
            continue

        v = extract_value(line, 'ต่ำ')
        if v is not None:
            result['ou_under_odds'] = v
            continue

    return result


def to_decimal(o):
    """แปลง malay-style odds (0.xx) เป็น decimal odds (1.xx)"""
    try:
        o = float(o)
    except (ValueError, TypeError):
        return 1.0
    return o + 1.0 if 0 < o < 1.1 else o


def shin_devig(oh, od, oa):
    """Shin's method — ลบ favorite-longshot bias ออกจากราคา 1X2"""
    try:
        pi = [1/oh, 1/od, 1/oa]
    except ZeroDivisionError:
        return 1/3, 1/3, 1/3
    sp = sum(pi)
    if sp <= 1.0:
        return pi[0]/sp, pi[1]/sp, pi[2]/sp
    lo, hi = 0.0, 1.0
    z = 0.0
    for _ in range(100):
        z = (lo + hi) / 2
        try:
            p = [(math.sqrt(z**2 + 4*(1-z)*pi_i) - z) / (2*(1-z)) for pi_i in pi]
            if sum(p) > 1: lo = z
            else: hi = z
        except (ValueError, ZeroDivisionError):
            break
    p = [(math.sqrt(z**2 + 4*(1-z)*pi_i) - z) / (2*(1-z)) for pi_i in pi]
    sp = sum(p)
    return p[0]/sp, p[1]/sp, p[2]/sp


def devig_2way(o1, o2):
    """Simple inverse devig สำหรับตลาด 2 ทาง (AH, OU)"""
    i1, i2 = 1/o1, 1/o2
    s = i1 + i2
    return i1/s, i2/s


def overround(*odds):
    return sum(1/o for o in odds) * 100
