-- Insight IC-4 (ทั้งกลุ่ม): ติดตาม KPI ทุกเดือนจากผลที่เก็บไว้ใน inv_result (1 แถว/เดือน)
-- K1 มูลค่าของเกิน (ล้าน) · K2 % ตัวขายดีที่ของขาด · K3 % สินค้าที่ยังขายอยู่ที่สต็อกพอดี · K4 กำไรที่เสีย/เดือน (ล้าน)
SELECT ca.ym,
       COUNT(*) AS sku,
       ROUND(SUM(r.excess_coi) / 1000000, 2) AS k1,
       ROUND(100.0 * SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.class_code = 'A' AND r.inv_status = 'Stock Out' THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.class_code = 'A' THEN 1 ELSE 0 END), 0), 1) AS k2,
       ROUND(100.0 * SUM(CASE WHEN r.product_status = 'ACTIVE' AND r.inv_status = 'Balanced' THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN r.product_status = 'ACTIVE' THEN 1 ELSE 0 END), 0), 1) AS k3,
       ROUND(SUM(CASE WHEN r.product_status = 'ACTIVE' THEN r.profit_restock ELSE 0 END) / 1000000, 2) AS k4
FROM inv_result r
JOIN calendar ca ON ca.month_no = r.month_no
GROUP BY ca.ym
ORDER BY ca.ym;
