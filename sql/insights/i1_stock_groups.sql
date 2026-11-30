-- =====================================================================
-- Insight 1 (ก): เงินจม/มูลค่าของที่ขายไม่ออกเท่าไหร่
-- ฐานจริง (มีต้นทุนใน product_cost): ใช้ ชิ้นในคลัง × ต้นทุน (COI) · ตัวที่ไม่มีต้นทุนใช้ราคาขายจริงแทน
-- ฐานเดโม (ไม่มีต้นทุน): ใช้ ชิ้นในคลัง × ราคาขายจริงปกติเป็นตัวแทน (proxy) · ณ เดือนล่าสุด
-- กลุ่ม 1-3 = สินค้าที่คำตัดสินเป็น 'เคลียร์' ทั้งหมด (ตรรกะเดียวกับหน้าภาพรวม) · กลุ่ม 4 = ที่เหลือ
-- จมโดยไม่รู้ตัว = ได้ 3-5 ดาว (ดาวกลางถึงดี จึงไม่ถูกมองว่ามีปัญหา) แต่หยุดขายหรือของค้าง
--   (ไม่นับสินค้าที่เลิกขายแล้ว เพราะรู้อยู่แล้วว่าต้องระบาย)
-- =====================================================================
WITH h AS (
    SELECT ph.product_id, ph.headline, ph.cover_month, ph.stock_qty, ph.stars, ph.decision,
           ph.stock_qty * COALESCE(NULLIF(pc.coi, 0), b.own_price, pr.price) AS stock_value,
           CASE WHEN pc.coi IS NOT NULL AND pc.coi > 0 THEN 1 ELSE 0 END AS has_coi
    FROM product_health ph
    JOIN calc_param p     ON p.m = ph.as_of_month_no
    JOIN calc_base b      ON b.product_id = ph.product_id
    JOIN product pr       ON pr.product_id = ph.product_id
    LEFT JOIN product_cost pc ON pc.product_id = ph.product_id
    WHERE ph.stock_qty > 0
),
g AS (
    SELECT CASE WHEN decision <> 'เคลียร์'         THEN 4
                WHEN headline LIKE 'เลิกขายแล้ว%' THEN 1
                WHEN headline LIKE 'หยุดขาย%'     THEN 2
                ELSE 3 END AS grp_no,
           stock_qty, stock_value, stars, has_coi
    FROM h
)
SELECT grp_no,
       CASE grp_no WHEN 1 THEN 'เลิกขายแล้ว ยังมีของ'
                   WHEN 2 THEN 'หยุดขาย (ไม่มียอด 6 ด.)'
                   WHEN 3 THEN 'ของค้าง (พอขายอีก > 12 ด. หรือไม่มียอดปกติ)'
                   ELSE 'ไม่ต้องเคลียร์ (ดัน / จับตา / หยุด)' END AS grp,
       COUNT(*) AS items,
       SUM(stock_qty) AS pcs,
       SUM(stock_value) AS stock_value,
       100.0 * SUM(stock_value) / NULLIF((SELECT SUM(stock_value) FROM g), 0) AS pct_value,
       SUM(CASE WHEN grp_no IN (2, 3) AND stars >= 3 THEN 1 ELSE 0 END) AS hidden_items,
       SUM(CASE WHEN grp_no IN (2, 3) AND stars >= 3 THEN stock_value ELSE 0 END) AS hidden_value,
       SUM(has_coi) AS coi_items,
       SUM(CASE WHEN has_coi = 0 THEN 1 ELSE 0 END) AS fallback_items
FROM g
GROUP BY grp_no
ORDER BY grp_no;
