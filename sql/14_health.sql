-- =====================================================================
-- ขั้น 5: ดาว 1-5 + คำตัดสิน (เอกสารสูตร ข้อ 4-5) -> ตาราง product_health
-- ดาว: ทำเงิน 40 · กำไร 30 · ขายออกเร็ว 20 · ขายทุกเดือน 10 (เหมือนระบบ MKT)
--   เรื่องไหนไม่มีข้อมูล (เช่น ไม่มีต้นทุน) ไม่นับ แล้วหารด้วยผลรวมน้ำหนักที่มีข้อมูล
--   ฐานข้อมูลทีมไม่มีต้นทุน = ทำเงิน 57% · เร็ว 29% · ทุกเดือน 14%
-- คำตัดสินไล่จากบนลงล่าง ข้อแรกที่ตรงใช้ข้อนั้น ทุกหน้าจอใช้ค่าจากตารางนี้
-- =====================================================================
DELETE FROM product_action WHERE as_of_month_no = (SELECT m FROM calc_param);
DELETE FROM product_health WHERE as_of_month_no = (SELECT m FROM calc_param);

INSERT INTO product_health (
    as_of_month_no, product_id, peer_level, peer_key, peer_name, price_tier, peer_n, age_month, n_months,
    normal_qty, normal_baht, qty3, stock_qty, repeat_qty, cover_month, should_have_month,
    reorder_point, trend_pct, trend_basis, group_trend_pct, drop3_pct,
    score_money, score_qty, score_branch, score_best3, score_speed, score_steady, score_total, score_launch, rank_launch, launch_n,
    rank_money, rank_qty, rank_branch, stars, headline, label, keep_selling, lifecycle, decision,
    score_margin, rank_margin, margin_pct)
WITH
s1 AS (
    SELECT b.product_id, b.age_month, b.n_months, b.normal_qty, b.normal_baht, b.qty3,
           b.stock_qty, b.repeat_qty, b.cover_month, b.should_have, b.reorder_point,
           b.trend_pct, b.trend_basis, b.qr6, b.qr6_ly, b.qr3, b.qr3_prev,
           b.sales6, b.stock_months3, b.stock_months6, b.months_stock12, b.steady_months,
           b.is_ended, b.is_stocked, b.is_member,
           pr.peer_level, pr.peer_key, pr.peer_name, pr.price_tier,
           sc.peer_n, sc.score_money, sc.score_qty, sc.score_branch, sc.score_best3,
           sc.rank_money, sc.rank_qty, sc.rank_branch, sc.group_trend_pct, sc.score_launch,
           sc.rank_launch, sc.launch_n,
           -- ยอดตก 3 ด. ล่าสุดเทียบยอดปกติ (%)
           100.0 * (1 - b.qty3 / NULLIF(b.normal_qty, 0)) AS drop3_pct,
           -- ขายออกเร็ว: พอขายอีก <=6 = 100 · <=9 = 75 · <=12 = 50 · <=24 = 25 · มากกว่า/ไม่มียอด = 0
           -- ไม่มีของในคลัง = วัดไม่ได้ (ว่าง) ไม่ใช่ "ขายเร็ว" แล้วเฉลี่ยน้ำหนักจากข้ออื่นแทน
           CASE WHEN b.stock_qty <= 0 THEN NULL
                WHEN b.cover_month IS NULL THEN 0
                WHEN b.cover_month <= 6  THEN 100
                WHEN b.cover_month <= 9  THEN 75
                WHEN b.cover_month <= 12 THEN 50
                WHEN b.cover_month <= 24 THEN 25
                ELSE 0 END AS score_speed,
           -- ขายทุกเดือน: เดือนที่ขายได้ >= ครึ่งหนึ่งของยอดปกติ ÷ เดือนที่มีของ
           100.0 * b.steady_months / NULLIF(b.months_stock12, 0) AS score_steady,
           -- หยุดขาย: ขายมา >= 6 เดือน, 6 ด. ล่าสุดไม่มียอด ทั้งที่มีของทุกเดือน และยังมีของวันนี้
           CASE WHEN b.age_month >= 6 AND b.sales6 = 0 AND b.stock_months6 = 6
                 AND b.stock_qty > 0 THEN 1 ELSE 0 END AS is_dead,
           -- ของค้าง: พอขายอีก > 12 เดือน
           CASE WHEN b.cover_month > p.stuck_month THEN 1 ELSE 0 END AS is_stuck,
           -- ต่างจากปีก่อน/ช่วงก่อน เป็นชิ้นต่อเดือน (ใช้กับสินค้าขายน้อย < 2 ชิ้น/เดือน)
           CASE WHEN b.trend_basis = 'YOY6' THEN (b.qr6 - b.qr6_ly) / 6.0
                WHEN b.trend_basis = 'M3'   THEN (b.qr3 - b.qr3_prev) / 3.0 END AS diff_pcs,
           p.w_money, p.w_speed, p.w_steady, p.drop_pct,
           cm.score_margin, cm.rank_margin, cm.margin_pct, p.w_margin
    FROM calc_base b
    JOIN calc_peer  pr ON pr.product_id = b.product_id
    JOIN calc_score sc ON sc.product_id = b.product_id
    JOIN calc_param p  ON 1 = 1
    LEFT JOIN calc_margin cm ON cm.product_id = b.product_id
),
s2 AS (
    SELECT s1.*,
           ROUND(( COALESCE(w_money * score_money, 0) + COALESCE(w_speed * score_speed, 0)
           + COALESCE(w_steady * score_steady, 0) + COALESCE(w_margin * score_margin, 0) )
           / NULLIF( CASE WHEN score_money  IS NULL THEN 0 ELSE w_money  END
                   + CASE WHEN score_margin IS NULL THEN 0 ELSE w_margin END
                   + CASE WHEN score_speed  IS NULL THEN 0 ELSE w_speed  END
                   + CASE WHEN score_steady IS NULL THEN 0 ELSE w_steady END, 0), 9) AS score_total,
           -- ยอดลดลงมากกว่ารุ่นที่คล้ายกัน (ข้อ 8) + ขายน้อยดูเป็นชิ้น + ไม่ใช่เพราะของน้อย
           CASE WHEN stock_months6 >= 5
                 AND ( (trend_basis = 'YOY6' AND trend_pct - group_trend_pct <= -40)
                    OR (trend_basis = 'M3'   AND trend_pct <= -30) )
                 AND (normal_qty >= 2 OR diff_pcs <= -1)
                THEN 1 ELSE 0 END AS is_falling,
           CASE WHEN (trend_basis = 'YOY6' AND trend_pct - group_trend_pct >= 25)
                  OR (trend_basis = 'M3'   AND trend_pct >= 25)
                THEN 1 ELSE 0 END AS is_growing,
           -- ยอดตกแรง: มีของครบทั้ง 3 ด. ล่าสุด (ตกเพราะขายไม่ออก ไม่ใช่เพราะของหมด)
           CASE WHEN normal_qty >= 1 AND age_month >= 6 AND stock_qty > 0
                 AND stock_months3 = 3 AND drop3_pct >= drop_pct THEN 1 ELSE 0 END AS is_crash
    FROM s1
),
s3 AS (
    SELECT s2.*,
           CASE WHEN is_dead = 1 THEN 1
                WHEN score_total >= 80 THEN 5
                WHEN score_total >= 60 THEN 4
                WHEN score_total >= 40 THEN 3
                WHEN score_total >= 20 THEN 2
                ELSE 1 END AS stars,
           -- ลำดับกฎหัวข้อสินค้า (ข้อแรกที่ตรงใช้ข้อนั้น)
           CASE WHEN is_ended = 1 THEN 1
                WHEN is_crash = 1 THEN 2
                WHEN is_stocked = 1 AND stock_qty <= 0 THEN 3
                WHEN is_dead = 1 THEN 4
                WHEN is_stuck = 1 THEN 5
                WHEN is_stocked = 1 AND cover_month < should_have THEN 6
                WHEN age_month < 6 THEN 7
                WHEN is_falling = 1 THEN 8
                ELSE 9 END AS rule_no
    FROM s2
)
SELECT p.m, s3.product_id, s3.peer_level, s3.peer_key, s3.peer_name, s3.price_tier, s3.peer_n, s3.age_month, s3.n_months,
       s3.normal_qty, s3.normal_baht, s3.qty3, s3.stock_qty, s3.repeat_qty, s3.cover_month,
       s3.should_have, s3.reorder_point, s3.trend_pct, s3.trend_basis, s3.group_trend_pct,
       s3.drop3_pct, s3.score_money, s3.score_qty, s3.score_branch, s3.score_best3,
       s3.score_speed, s3.score_steady, s3.score_total, s3.score_launch, s3.rank_launch, s3.launch_n,
       s3.rank_money, s3.rank_qty, s3.rank_branch, s3.stars,
       -- หัวข้อสินค้า
       CASE s3.rule_no
         WHEN 1 THEN CASE WHEN s3.stock_qty > 0
                          THEN CONCAT('เลิกขายแล้ว · กำลังระบาย เหลือ ', CAST(s3.stock_qty AS SIGNED), ' ชิ้น')
                          WHEN s3.score_best3 >= 67 AND s3.peer_n + 1 >= 5
                          THEN 'เลิกขายแล้ว · หมดแล้ว · น่าเอากลับมาขาย'
                          ELSE 'เลิกขายแล้ว · หมดแล้ว' END
         WHEN 2 THEN '3 ด. ล่าสุด ยอดตกแรง ทั้งที่มีของ'
         WHEN 3 THEN CASE WHEN s3.score_qty >= 60 AND s3.normal_qty > 0 THEN 'ของหมด ทั้งที่ขายดี' ELSE 'ของหมด' END
         WHEN 4 THEN 'หยุดขาย: ไม่มียอด 6 ด. ทั้งที่มีของ'
         WHEN 5 THEN CONCAT('ของค้าง: พอขายอีก ', ROUND(s3.cover_month, 1), ' เดือน')
         WHEN 6 THEN 'ขายดี ของใกล้หมด'
         WHEN 7 THEN CASE WHEN s3.score_launch < 30 THEN 'สินค้าใหม่ · ยอดช่วงเปิดตัวช้ากว่ารุ่นอื่น'
                          WHEN s3.score_launch IS NULL THEN 'สินค้าใหม่ · ยังไม่มีรุ่นให้เทียบช่วงเปิดตัว'
                          ELSE 'สินค้าใหม่ · ยอดช่วงเปิดตัวไม่ช้ากว่ารุ่นอื่น' END
         WHEN 8 THEN 'ยอดลดลงมากกว่ารุ่นที่คล้ายกัน'
         ELSE CASE WHEN s3.stars >= 4 AND s3.is_stocked = 0 THEN 'ขายดี · สั่งผลิตตามออเดอร์'
                   WHEN s3.stars >= 4 THEN 'ขายดี ของพอดี'
                   WHEN s3.stars = 3  THEN 'ขายได้ปกติ'
                   ELSE 'ขายได้น้อยกว่ารุ่นที่คล้ายกัน' END
       END,
       -- ป้ายใต้ดาว
       CASE WHEN s3.rule_no = 1 THEN 'เลิกขายแล้ว'
            WHEN s3.rule_no = 2 THEN 'ต้องจับตา'
            WHEN s3.stars >= 4 THEN 'ดี'
            WHEN s3.stars = 3  THEN 'กลาง'
            ELSE 'น้อย' END,
       -- ควรขายต่อไหม
       CASE WHEN s3.rule_no = 1 THEN 'เลิกขายแล้ว'
            WHEN s3.rule_no = 2 THEN 'ต้องจับตา'
            WHEN s3.stars >= 4 AND s3.is_stuck = 1   THEN 'ไปต่อ · ระบายก่อนสั่ง'
            WHEN s3.stars >= 4 AND s3.is_falling = 1 THEN 'ไปต่อแบบระวัง'
            WHEN s3.stars >= 4 THEN 'ไปต่อ'
            WHEN s3.stars = 3  THEN 'ไปต่อแบบระวัง'
            ELSE 'พิจารณาเลิก' END,
       -- ยอดขายไปทางไหน (วงจรสินค้า) ลำดับตามเอกสาร
       CASE WHEN s3.is_crash = 1 THEN 'ยอดตกแรง'
            WHEN s3.is_ended = 1 THEN 'เลิกขายแล้ว'
            WHEN s3.normal_qty < 2 AND s3.diff_pcs IS NOT NULL THEN
                 CASE WHEN ABS(s3.diff_pcs) < 1 THEN 'ทรงตัว (ขายน้อย ดูเป็นชิ้น)'
                      WHEN s3.diff_pcs < 0 THEN 'ลดลง (ขายน้อย ดูเป็นชิ้น)'
                      ELSE 'โต (ขายน้อย ดูเป็นชิ้น)' END
            WHEN s3.is_dead = 1 THEN 'หยุดขาย'
            WHEN s3.age_month < 6 THEN 'ใหม่'
            WHEN s3.is_falling = 1 THEN 'ลดลง'
            WHEN s3.is_growing = 1 THEN 'โต'
            ELSE 'ทรงตัว' END,
       -- คำตัดสินหลักของกลุ่ม: ดัน / จับตา / หยุด / เคลียร์
       --   ลำดับเดียวกับหัวข้อสินค้า: เลิกขาย -> ยอดตกแรง (จับตา: หาสาเหตุก่อน ยังไม่ระบาย)
       --   -> มีของจมที่ต้องระบาย = เคลียร์ (เลิกขายแต่มีของ, หยุดขาย, ของค้าง > 12 ด., ขายมา 6 ด. แต่ไม่มียอดปกติ)
       --   ที่เหลือตาม "ควรขายต่อไหม": ไปต่อ = ดัน · พิจารณาเลิก = หยุด · อื่น ๆ = จับตา
       CASE WHEN s3.is_ended = 1 AND s3.stock_qty <= 0 THEN 'เลิกขายแล้ว'
            WHEN s3.rule_no = 2 THEN 'จับตา'
            WHEN s3.stock_qty > 0
             AND (s3.is_ended = 1 OR s3.is_dead = 1 OR s3.is_stuck = 1
                  OR (s3.normal_qty = 0 AND s3.age_month >= 6)) THEN 'เคลียร์'
            WHEN s3.stars <= 2 THEN 'หยุด'
            WHEN s3.stars >= 4 AND s3.is_falling = 0 THEN 'ดัน'
            ELSE 'จับตา' END,
       s3.score_margin, s3.rank_margin, s3.margin_pct
FROM s3
JOIN calc_param p ON 1 = 1;
