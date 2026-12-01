-- =====================================================================
-- Insight 6 (ข): สัญญาณเตือน: สินค้าที่หลุดจาก "ดัน" ใน 3 เดือนล่าสุด
-- เรียงตามยอดขายปกติ (บาท/เดือน · 12 ด.) ณ 3 เดือนก่อน = ตัวที่เคยทำเงินมากก่อน
-- =====================================================================
SELECT ROW_NUMBER() OVER (ORDER BY a.normal_baht DESC, a.product_id) AS priority_no,
       a.product_id, pr.product_name, a.peer_name, b.decision AS now_decision, b.headline,
       a.stars AS stars_before, b.stars AS stars_now,
       a.normal_baht AS baht_before, b.qty3, b.normal_qty
FROM product_health a
JOIN calc_param p ON a.as_of_month_no = p.m - 3
JOIN product_health b ON b.product_id = a.product_id AND b.as_of_month_no = p.m
JOIN product pr ON pr.product_id = a.product_id
WHERE a.decision = 'ดัน' AND b.decision <> 'ดัน'
ORDER BY priority_no;
