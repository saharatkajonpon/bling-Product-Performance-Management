-- Insight IC-2 (กมลพรรณ): ของขาดในสินค้าที่ยังขายอยู่ เสียเงินเท่าไร และถ้าเติมของจะได้กำไรคืนเท่าไร
-- กำไรที่เสียไปแล้วแน่ ๆ = (Lead Time - ขายได้อีกกี่เดือน) x ยอดปกติ x กำไรต่อชิ้น (สั่งวันนี้ก็มาไม่ทัน)
-- กำไรที่ได้คืนต่อเดือนถ้าเติมของ = ยอดปกติ x (ราคาขายจริง - ทุน)
WITH s AS (
    SELECT MAX(CASE WHEN setting_key = 'as_of_month_no' THEN setting_value END) AS as_of FROM inv_setting
)
SELECT r.class_code,
       COUNT(*) AS sku,
       SUM(CASE WHEN r.repeat_qty > 0 THEN 1 ELSE 0 END) AS sku_with_repeat,
       SUM(CASE WHEN r.stock_qty <= 0 THEN 1 ELSE 0 END) AS sku_zero_stock,
       ROUND(SUM(r.lost_baht_month), 0) AS lost_sales_month,
       ROUND(SUM(r.profit_lost_fixed), 0) AS profit_lost_fixed,
       ROUND(SUM(r.profit_restock), 0) AS profit_back_month,
       ROUND(AVG(r.short_month), 2) AS short_avg,
       ROUND(AVG(r.trim_qty), 2) AS normal_qty_avg
FROM inv_result r CROSS JOIN s
WHERE r.month_no = s.as_of AND r.product_status = 'ACTIVE' AND r.inv_status = 'Stock Out'
GROUP BY r.class_code
ORDER BY SUM(r.profit_restock) DESC;
