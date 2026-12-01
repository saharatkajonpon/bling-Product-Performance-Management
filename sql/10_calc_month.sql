-- =====================================================================
-- ขั้น 1: ตารางสินค้า x เดือน (24 เดือนล่าสุดถึงเดือน as-of)
-- เติมเดือนที่ไม่มียอดเป็น 0 เพื่อให้นับเดือนได้ถูก
-- ใช้กับ: ยอดปกติ, ยอด 3/6 ด., เทียบปีก่อน, ราคาปกติของตัวเอง
-- =====================================================================
DELETE FROM calc_month;

INSERT INTO calc_month
    (product_id, month_no, qty, baht, project_qty, normal_baht, stock_begin, has_stock, sold)
SELECT pr.product_id,
       c.month_no,
       COALESCE(s.qty, 0),
       COALESCE(s.sales_baht, 0),
       COALESCE(s.project_qty, 0),
       COALESCE(s.normal_price_baht, 0),
       COALESCE(st.stock_begin, 0),
       CASE WHEN COALESCE(s.qty, 0) > 0 OR COALESCE(st.stock_begin, 0) > 0 THEN 1 ELSE 0 END,
       CASE WHEN COALESCE(s.qty, 0) > 0 THEN 1 ELSE 0 END
FROM product pr
JOIN calc_param p ON 1 = 1
JOIN calendar c
  ON c.month_no BETWEEN p.m - 23 AND p.m
 AND c.month_no >= pr.first_in_month_no
LEFT JOIN sales_month s  ON s.product_id  = pr.product_id AND s.month_no  = c.month_no
LEFT JOIN stock_month st ON st.product_id = pr.product_id AND st.month_no = c.month_no;

-- ---------------------------------------------------------------------
-- 6 เดือนแรกหลังเริ่มขายของทุกสินค้า (ใช้เทียบสินค้าใหม่กับรุ่นอื่น)
-- เริ่มขาย = เดือนที่รับเข้า ถ้าเดือนนั้นยังไม่มียอดให้ข้ามไปเดือนถัดไป
-- ---------------------------------------------------------------------
DELETE FROM calc_life;

INSERT INTO calc_life (product_id, life_no, qty)
WITH st AS (
    SELECT pr.product_id,
           pr.first_in_month_no + CASE WHEN COALESCE(s.qty, 0) > 0 THEN 0 ELSE 1 END AS eff_start
    FROM product pr
    LEFT JOIN sales_month s
      ON s.product_id = pr.product_id AND s.month_no = pr.first_in_month_no
)
SELECT st.product_id,
       c.month_no - st.eff_start + 1,
       COALESCE(s.qty, 0)
FROM st
JOIN calc_param p ON 1 = 1
JOIN calendar c
  ON c.month_no BETWEEN st.eff_start AND st.eff_start + 5
 AND c.month_no <= p.m
LEFT JOIN sales_month s ON s.product_id = st.product_id AND s.month_no = c.month_no;
