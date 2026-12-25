"""Gate 5 — เทียบ Stat (ฟอร์ม 5 นัด) กับตลาด: เป็นตัวเตือน/ตัวปรับ ไม่เปลี่ยน Win Rate"""
from .config import (
    EXTREME_DIVERGENCE_THRESHOLD, MODERATE_DIVERGENCE_THRESHOLD,
    MULT_EXTREME_AGAINST, MULT_LOW_DIVERGENCE,
)


def classify_league_tier(league_name, has_ranking, home_team="", away_team=""):
    """
    จำแนกตลาดเป็น tier ตามสัญญาณที่หาได้จากชื่อลีก + ชื่อทีม + การมี ranking
    Returns: 'women' | 'cup_no_rank' | 'major' | 'niche'
    หมายเหตุ: ชื่อลีกอย่างเดียวอาจไม่พอ (เช่น "Nadeshiko League" ไม่มีคำว่า
    "women" ตรงๆ) จึงเช็คชื่อทีมประกอบด้วย เพราะทีมหญิงมักมีคำว่า "Women"/"Ladies"
    ต่อท้ายชื่อทีมแม้ลีกจะไม่มีคำนั้น
    """
    combined = f"{league_name or ''} {home_team or ''} {away_team or ''}".lower()
    women_keywords = ['women', 'ladies', 'หญิง', 'nadeshiko', 'feminin', 'femenino',
                      "women's", 'wsl', 'frauen']
    if any(kw in combined for kw in women_keywords):
        return 'women'
    name_lower = (league_name or "").lower()
    major_keywords = ['world cup', 'champions league', 'premier league', 'la liga',
                      'serie a', 'bundesliga', 'fifa', 'euro ', 'uefa']
    if any(kw in name_lower for kw in major_keywords):
        return 'major'
    if not has_ranking:
        return 'cup_no_rank'
    return 'niche'


def stat_p_home_from_inputs(home_w, home_d, home_l, home_gf, home_ga,
                             away_w, away_d, away_l, away_gf, away_ga):
    """คำนวณ Stat-based P(Home win) จาก 5 นัดหลังสุด"""
    home_gpg  = home_gf / 5; away_gpg  = away_gf / 5
    home_gapg = home_ga / 5; away_gapg = away_ga / 5
    home_form_score = home_w * 3 + home_d
    away_form_score = away_w * 3 + away_d
    denom = home_form_score + away_form_score
    stat_p_home_raw = home_form_score / denom if denom > 0 else 0.5
    home_gd = home_gpg - home_gapg
    away_gd = away_gpg - away_gapg
    gd_factor = (home_gd - away_gd) * 0.05
    stat_p_home = max(0.10, min(0.85, stat_p_home_raw + gd_factor))
    stat_lh = (home_gpg + away_gapg) / 2
    stat_la = (away_gpg + home_gapg) / 2
    stat_total = stat_lh + stat_la
    return stat_p_home, stat_total, stat_lh, stat_la


def evaluate_gate5(league_name, home_rank, away_rank,
                    home_w, home_d, home_l, home_gf, home_ga,
                    away_w, away_d, away_l, away_gf, away_ga,
                    market_p_home, ou_line, home_team="", away_team=""):
    """ประเมิน Gate 5 ทั้งหมด -- คืนค่า dict พร้อม warnings/signals"""
    has_ranking = (home_rank != "-" and away_rank != "-")
    league_tier = classify_league_tier(league_name, has_ranking, home_team, away_team)

    stat_p_home, stat_total, stat_lh, stat_la = stat_p_home_from_inputs(
        home_w, home_d, home_l, home_gf, home_ga,
        away_w, away_d, away_l, away_gf, away_ga
    )

    divergence_wl = stat_p_home - market_p_home
    home_wr_5g = home_w / 5
    away_wr_5g = away_w / 5
    extreme_wr = (home_wr_5g in (0.0, 1.0)) or (away_wr_5g in (0.0, 1.0))

    signals = []
    abs_div = abs(divergence_wl)
    if abs_div >= EXTREME_DIVERGENCE_THRESHOLD:
        favored_side = "Home" if divergence_wl > 0 else "Away"
        signals.append({
            'type': 'warning', 'level': 'high',
            'title': f"EXTREME DIVERGENCE (D{divergence_wl*100:+.0f}%)",
            'detail': (f"Stat บอก {favored_side} ได้เปรียบกว่าตลาดมาก (≥40%) — เคสแบบนี้พบน้อย "
                      "(11 เคสในข้อมูลล่าสุด, เล่นตาม Stat ชนะ ~70% แต่ sample ยังเล็กเกินสรุป) "
                      "ความต่างที่สูงผิดปกติอาจมาจาก small-sample noise ใน 5 นัด "
                      f"แนะนำตรวจ stat input ซ้ำว่าผิดปกติไหม")
        })
    elif abs_div >= MODERATE_DIVERGENCE_THRESHOLD:
        favored_side = "Home" if divergence_wl > 0 else "Away"
        signals.append({
            'type': 'info', 'level': 'low',
            'title': f"Moderate Divergence (D{divergence_wl*100:+.0f}%)",
            'detail': (f"Stat เชียร์ {favored_side} ต่างจากตลาด 15-40% — จากข้อมูลล่าสุด 97 เคส "
                      "โซนนี้เกือบ 50/50 ทั้งเล่นตาม Stat และตาม Market (ไม่มี edge ชัด) "
                      f"แนะนำใช้สัญญาณอื่น (COMBO/AH Home confidence) ประกอบการตัดสินใจแทน")
        })
    else:
        signals.append({
            'type': 'success', 'level': 'low',
            'title': f"Low Divergence (D{divergence_wl*100:+.0f}%)",
            'detail': "Stat กับ Market ใกล้เคียงกัน -- ไม่มีสัญญาณขัดแย้งที่ต้องระวังเป็นพิเศษ"
        })

    divergence_goals = stat_total - ou_line
    if league_tier in ('women', 'cup_no_rank') and divergence_goals > 0.3:
        signals.append({
            'type': 'opportunity', 'level': 'medium',
            'title': f"Low-Liquidity Goals Signal ({league_tier})",
            'detail': (f"ตลาดนี้เป็น {league_tier} (liquidity ต่ำ) และ Stat total goals "
                      f"({stat_total:.2f}) สูงกว่า Market line ({ou_line}) อยู่ {divergence_goals:+.2f} "
                      "-- จากหลักฐานเบื้องต้น ตลาดประเภทนี้อาจ undervalue goals "
                      f"(sample เล็กมาก ใช้เป็นข้อมูลประกอบเท่านั้น)")
        })

    if extreme_wr:
        which = []
        if home_wr_5g in (0.0, 1.0): which.append(f"Home WR={home_wr_5g*100:.0f}%")
        if away_wr_5g in (0.0, 1.0): which.append(f"Away WR={away_wr_5g*100:.0f}%")
        signals.append({
            'type': 'neutral', 'level': 'info',
            'title': f"Extreme WR Detected ({', '.join(which)})",
            'detail': ("จากหลักฐานที่เก็บมา Extreme WR (0%/100% ใน 5 นัด) "
                      "ไม่ใช่ตัวบ่งชี้ที่เชื่อถือได้ ว่า Stat จะถูกหรือผิด (ผลออกมาแบบผสมกัน) "
                      "-- เป็นแค่ข้อสังเกต ไม่ใช่ signal")
        })

    return {
        'league_tier': league_tier,
        'stat_p_home': stat_p_home,
        'stat_total': stat_total,
        'stat_lh': stat_lh, 'stat_la': stat_la,
        'divergence_wl': divergence_wl,
        'divergence_goals': divergence_goals,
        'home_wr_5g': home_wr_5g, 'away_wr_5g': away_wr_5g,
        'extreme_wr_flag': extreme_wr,
        'ranking_agrees': has_ranking,
        'signals': signals,
    }


def gate5_confidence_adjustment(gate5_result, recommended_side_is_home):
    """
    แปลง Gate 5 signals เป็นคำแนะนำปรับ confidence ตามหลักฐานจริง 60 เคส
    Returns: (adjustment_label, adjustment_color, suggested_bet_multiplier)
    """
    abs_div = abs(gate5_result['divergence_wl'])
    stat_favors_home = gate5_result['divergence_wl'] > 0
    # Best Bet ตรงกับฝั่งที่ Stat เชียร์ไหม? (ถ้าตรง = กำลังเล่นตาม stat = เสี่ยงตามหลักฐาน)
    aligns_with_stat = (stat_favors_home == recommended_side_is_home)
    has_opportunity = any(s['type'] == 'opportunity' for s in gate5_result['signals'])

    if abs_div >= EXTREME_DIVERGENCE_THRESHOLD:
        if aligns_with_stat:
            return ("ℹ️ Diverge สูง (≥40%) — ข้อมูลล่าสุด 11 เคสเล่นตาม Stat ~70% (ยังน้อย เฝ้าดู)",
                    "#4a7a60", MULT_EXTREME_AGAINST)
        return ("ℹ️ Extreme Divergence แต่ Best Bet ฝั่งตรงข้าม Stat — สอดคล้องตลาด",
                "#4a7a60", 1.0)
    elif abs_div >= MODERATE_DIVERGENCE_THRESHOLD:
        if aligns_with_stat:
            return ("ℹ️ Best Bet ตามฝั่ง Stat ในโซน 15-40% — ข้อมูลล่าสุด 97 เคส เกือบ 50/50 "
                    "(ไม่มี edge ชัด ไม่ต้องลดเงินเป็นพิเศษ)",
                    "#4a7a60", 1.0)
        return ("ℹ️ Best Bet ฝั่งตรงข้าม Stat ในโซน Moderate — โซนนี้เกือบ 50/50",
                "#4a7a60", 1.0)
    else:
        # Low divergence — stat เชื่อถือได้ (WR~57% ใน AH)
        if has_opportunity:
            return ("💡 Low Divergence + Low-Liquidity Goals Signal", "#00b4ff", MULT_LOW_DIVERGENCE)
        return ("✅ Low Divergence — Stat สอดคล้องตลาด เชื่อถือได้", "#00ff88", MULT_LOW_DIVERGENCE)
