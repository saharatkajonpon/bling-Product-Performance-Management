-- Insight IC-3 (สหรัฐ): มูลค่าสต็อกรายเดือน (ทุน) เทียบของที่ขายออก และของที่รับเข้า 24 เดือน
-- ของรับเข้าในเดือน = สต็อกต้นเดือนถัดไป - สต็อกต้นเดือนนี้ + ที่ขายออก
-- แยก Class A (ตัวขายดี) ออกมา เพื่อดูว่าตอนยอดขายตก ยังสั่งของเข้าต่อหรือไม่
-- หมายเหตุ: คิดมูลค่าด้วยทุนต่อชิ้นปัจจุบัน (แปลงตัวเลขแล้ว) · Class = Class เดือนล่าสุด
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) AS as_of FROM inv_setting
),
c AS (
    SELECT r.product_id, r.class_code FROM inv_result r CROSS JOIN s WHERE r.month_no = s.as_of
),
st AS (
    SELECT sm.month_no,
           SUM(sm.stock_begin * pc.coi) AS stock_all,
           SUM(CASE WHEN c.class_code = 'A' THEN sm.stock_begin * pc.coi ELSE 0 END) AS stock_a
    FROM stock_month sm
    JOIN c ON c.product_id = sm.product_id
    JOIN product_cost pc ON pc.product_id = sm.product_id
    CROSS JOIN s
    WHERE sm.month_no BETWEEN s.as_of - 23 AND s.as_of + 1
    GROUP BY sm.month_no
),
so AS (
    SELECT sa.month_no,
           SUM(sa.qty * pc.coi) AS sold_all,
           SUM(CASE WHEN c.class_code = 'A' THEN sa.qty * pc.coi ELSE 0 END) AS sold_a
    FROM sales_month sa
    JOIN c ON c.product_id = sa.product_id
    JOIN product_cost pc ON pc.product_id = sa.product_id
    CROSS JOIN s
    WHERE sa.month_no BETWEEN s.as_of - 23 AND s.as_of
    GROUP BY sa.month_no
)
SELECT ca.ym,
       ROUND(st.stock_all / 1000000, 2) AS stock_all_m,
       ROUND(st.stock_a / 1000000, 2)   AS stock_a_m,
       ROUND(COALESCE(so.sold_all, 0) / 1000000, 2) AS sold_all_m,
       ROUND(COALESCE(so.sold_a, 0) / 1000000, 2)   AS sold_a_m,
       ROUND((nx.stock_all - st.stock_all + COALESCE(so.sold_all, 0)) / 1000000, 2) AS inflow_all_m,
       ROUND((nx.stock_a - st.stock_a + COALESCE(so.sold_a, 0)) / 1000000, 2)       AS inflow_a_m
FROM st
JOIN calendar ca ON ca.month_no = st.month_no
LEFT JOIN st nx ON nx.month_no = st.month_no + 1
LEFT JOIN so ON so.month_no = st.month_no
CROSS JOIN s
WHERE st.month_no <= s.as_of
ORDER BY st.month_no;
