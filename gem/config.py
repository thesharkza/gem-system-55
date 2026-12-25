"""ค่าคงที่ทั้งหมดของระบบ — ปรับเกณฑ์ที่ไฟล์นี้ไฟล์เดียว

หลักการ: 1) รักษาทุนก่อน  2) Win Rate สำคัญกว่า EV  3) ข้ามมากกว่าลง
"""

DB_TABLE = "gem5_predictions"

SIDES = ('AH Home', 'AH Away', 'OU Over', 'OU Under')

# ฝั่งที่ไม่ให้ลงแม้ผ่าน Gate: ข้อมูล 236 เคส ทีมเยือนในบอล niche ชนะ ~45%
# และบิล AH Away ที่ Gate แนะนำชนะแค่ ~40%
EXCLUDED_SIDES = ('AH Away',)

# ค่า bet_phase ของคู่ที่จดผลอย่างเดียว ไม่ลงเงินจริง (1, 2 = Phase ที่ลงเงิน)
PAPER_PHASE = 0

# ── Gate 1-4 (บังคับ) ──
GATE1_MAX_OVERROUND = 106.0  # ค่าน้ำเฉลี่ย AH/OU สูงสุด (%)
GATE2_MIN_WINRATE = 0.55
ODDS_MIN = 1.72
ODDS_MAX = 2.20
GATE4_MAX_DIVERGENCE = 0.15  # Math vs Market สูงสุดที่ยอมรับได้

# ── Gate 5 (Stat vs Market) ──
# ข้อมูล 97 เคส: โซน 15-40% เกือบ 50/50; ≥40% เล่นตาม Stat ดูดีแต่ sample เล็ก (11 เคส)
MODERATE_DIVERGENCE_THRESHOLD = 0.15
EXTREME_DIVERGENCE_THRESHOLD = 0.40
MULT_EXTREME_AGAINST = 0.7   # ตัวคูณเงินในโหมด REDUCE เมื่อเล่นตาม Stat ในโซน ≥40%
MULT_LOW_DIVERGENCE = 1.0

GATE5_MODE_SKIP = "skip"      # ข้ามเคสที่ Best Bet ตามฝั่ง Stat ในโซนเสี่ยง (default)
GATE5_MODE_REDUCE = "reduce"  # ลดเงินแทนการข้าม
GATE5_MODE_FLIP = "flip"      # พลิกไปฝั่งตลาดในโซน 15-40%

# ── สัญญาณเสริม (ทดลอง) — ล่าสุด 249 เคส, p~0.03 ยังไม่ผ่าน Bonferroni ──
OVERROUND_EDGE_THRESHOLD = 104.7     # ah_overround เดี่ยว (อ่อนลงแล้ว)
OU_OVERROUND_EDGE_THRESHOLD = 104.8  # ou_overround (ใช้ใน COMBO)
AWAY_FORM_EDGE_THRESHOLD = 0.40      # away_wr_5g ไม่เกินนี้ = ฟอร์มแย่
CONCEDED_EDGE_THRESHOLD = 1.3        # ค่าเฉลี่ยเสียประตูต่อทีมต่อนัด
AH_HOME_ODDS_MAX = 1.90              # ตลาดเชียร์เจ้าบ้าน
AH_HOME_OVERRIDE_SCORE = 4           # ≥4/5 สัญญาณ → เล่น AH Home ได้แม้อยู่โซนเสี่ยง

TIER_COLORS = {'women': '#9b59b6', 'major': '#00b4ff', 'niche': '#4a7a60', 'cup_no_rank': '#ff8c00'}
