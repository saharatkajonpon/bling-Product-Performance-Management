-- =====================================================================
-- Insight 3 (ก): ตัวโชว์วางถูกสาขาไหม · 12 ด. ล่าสุด
-- ใช้ค่า "เหมาะกับสาขา" จาก calc_fit (สูตรเดียวกับงาน VM)
-- ผลของตัวโชว์ (กี่เท่า) คิดที่เดียวใน i3_paired.sql
-- =====================================================================
WITH f AS (
    SELECT cf.product_id, cf.branch_code, cf.qty12, cf.fit,
           CASE WHEN cf.display_qty > 0 THEN 1 ELSE 0 END AS has_display
    FROM calc_fit cf
    JOIN product_health ph ON ph.product_id = cf.product_id
    JOIN calc_param p      ON p.m = ph.as_of_month_no
    WHERE ph.keep_selling <> 'เลิกขายแล้ว'
)
SELECT 'สาขาที่มีตัวโชว์' AS grp,
       COUNT(*) AS pairs,
       AVG(fit) AS avg_fit,
       100.0 * AVG(CASE WHEN fit < 0.8 THEN 1 ELSE 0 END)  AS pct_fit_low,
       100.0 * AVG(CASE WHEN fit >= 1.2 THEN 1 ELSE 0 END) AS pct_fit_high,
       AVG(qty12) / 12.0 AS avg_qty_month
FROM f WHERE has_display = 1
UNION ALL
SELECT 'สาขาที่ไม่มีตัวโชว์', COUNT(*), AVG(fit),
       100.0 * AVG(CASE WHEN fit < 0.8 THEN 1 ELSE 0 END),
       100.0 * AVG(CASE WHEN fit >= 1.2 THEN 1 ELSE 0 END),
       AVG(qty12) / 12.0
FROM f WHERE has_display = 0;
