-- =====================================================================
-- Insight 7 (ก): สินค้าใหม่ดาวรุ่ง (วางขายไม่ถึง 6 เดือน)
-- คะแนนช่วงเปิดตัว = เทียบยอดเฉลี่ย k เดือนแรก กับ k เดือนแรกของรุ่นอื่นในกลุ่ม (0-100)
-- ดาวรุ่ง = คะแนนช่วงเปิดตัว 60+ = กลุ่มบน (เส้นแบ่งเดียวกับทั้งระบบ) · แสดงเป็นอันดับ X จาก N
-- =====================================================================
SELECT ROW_NUMBER() OVER (ORDER BY ph.score_launch DESC, ph.normal_baht DESC, ph.product_id) AS priority_no,
       ph.product_id, pr.product_name, ph.peer_name, ph.age_month, ph.score_launch, ph.rank_launch, ph.launch_n,
       ph.normal_qty, ph.normal_baht, ph.stock_qty, ph.cover_month, ph.should_have_month, ph.decision,
       -- สินค้าสั่งผลิตตามออเดอร์ (ORDER) ไม่เก็บของล่วงหน้า จึงไม่นับว่าต้องสั่งเพิ่ม
       CASE WHEN pr.status = 'ORDER' THEN 0
            WHEN ph.cover_month < ph.should_have_month OR ph.stock_qty <= 0 THEN 1 ELSE 0 END AS need_stock
FROM product_health ph
JOIN calc_param p ON p.m = ph.as_of_month_no
JOIN product pr ON pr.product_id = ph.product_id
WHERE ph.age_month < 6 AND ph.score_launch >= 60 AND pr.status NOT IN ('Clearance', 'Discontinued')
ORDER BY priority_no;
