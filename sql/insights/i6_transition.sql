-- =====================================================================
-- Insight 6 (ก): คำตัดสินเปลี่ยนไปอย่างไรใน 3 เดือน (ตารางย้ายกลุ่ม)
-- เทียบคำตัดสิน ณ 3 เดือนก่อน กับ ณ เดือนล่าสุด ของสินค้าตัวเดียวกัน
-- =====================================================================
SELECT a.decision AS from_decision, b.decision AS to_decision, COUNT(*) AS n
FROM product_health a
JOIN calc_param p ON a.as_of_month_no = p.m - 3
JOIN product_health b ON b.product_id = a.product_id AND b.as_of_month_no = p.m
GROUP BY a.decision, b.decision
ORDER BY a.decision, b.decision;
