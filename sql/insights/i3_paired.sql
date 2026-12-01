-- =====================================================================
-- Insight 3 (ค): ทดสอบแบบจับคู่ (paired) · 12 ด. ล่าสุด
-- 1 แถว = สินค้า 1 ตัวที่มีทั้งสาขาที่มีตัวโชว์และสาขาที่ไม่มี
-- เทียบ "ยอดต่อสาขาต่อเดือน" ของสินค้าเดียวกัน จึงตัดผลของความต่างระหว่างสินค้าออกไป
-- ใช้ความเหมาะกับสาขา (fit) แทนยอดดิบ เพื่อหักผลที่สาขาใหญ่ขายได้มากกว่าทุกสินค้าอยู่แล้ว
-- =====================================================================
WITH f AS (
    SELECT cf.product_id, cf.qty12, cf.fit,
           CASE WHEN cf.display_qty > 0 THEN 1 ELSE 0 END AS has_display
    FROM calc_fit cf
    JOIN product_health ph ON ph.product_id = cf.product_id
    JOIN calc_param p      ON p.m = ph.as_of_month_no
    WHERE ph.keep_selling <> 'เลิกขายแล้ว'
)
SELECT product_id,
       AVG(CASE WHEN has_display = 1 THEN fit END) AS fit_disp,
       AVG(CASE WHEN has_display = 0 THEN fit END) AS fit_nodisp,
       AVG(CASE WHEN has_display = 1 THEN qty12 END) / 12.0 AS q_disp,
       AVG(CASE WHEN has_display = 0 THEN qty12 END) / 12.0 AS q_nodisp
FROM f
GROUP BY product_id
HAVING SUM(has_display) > 0 AND SUM(1 - has_display) > 0;
