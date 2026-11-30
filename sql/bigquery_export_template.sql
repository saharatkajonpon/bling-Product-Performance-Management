-- =====================================================================
-- ตัวอย่าง SQL ดึงยอดรวมรายเดือนจาก BigQuery (ตาราง SO) ออกเป็น CSV
-- ใช้ใน BigQuery Console ของบริษัท (อ่านอย่างเดียว ไม่แก้ตารางต้นทาง)
-- แล้วบันทึกผลเป็น CSV ไว้ที่ data/raw_private/ -> เมนู 9 > 3 ปิดชื่อข้อมูล
--
-- ⚠️ ไม่ดึง Profit / ต้นทุน / ข้อมูลลูกค้า / เลข SO รายบิล  มีแค่ยอดรวมรายเดือน
-- ⚠️ ต้องได้รับอนุญาตจากบริษัทก่อนนำข้อมูลมาใช้ในโครงงาน
-- ชื่อคอลัมน์ที่อยู่ใน <<...>> ให้เปลี่ยนเป็นชื่อจริงในตาราง SO
-- =====================================================================

-- 1) sales_month.csv : สินค้า x เดือน
SELECT
  <<รหัสสินค้า>>                                         AS product_id,
  FORMAT_DATE('%Y-%m', DATE(<<วันที่ขาย>>))               AS ym,
  SUM(<<จำนวนชิ้น>>)                                     AS qty,
  ROUND(SUM(SO_Total_Amount), 2)                         AS sales_baht,
  SUM(IF(Chanel = 'Project', <<จำนวนชิ้น>>, 0))          AS project_qty,
  ROUND(SUM(TotalNormalPrice), 2)                        AS normal_price_baht,
  SUM(IF(<<มีโปรโมชั่น>>, <<จำนวนชิ้น>>, 0))             AS promo_qty,
  COUNT(DISTINCT <<เลขบิล>>)                             AS bills          -- นับจำนวนเท่านั้น ไม่ส่งเลขบิล
FROM `YOUR_PROJECT.YOUR_DATASET.SO`
WHERE DATE(<<วันที่ขาย>>) < DATE_TRUNC(CURRENT_DATE('Asia/Bangkok'), MONTH)   -- ไม่เอาเดือนที่ยังไม่จบ
GROUP BY product_id, ym
ORDER BY product_id, ym;

-- 2) sales_branch_month.csv : สินค้า x สาขา x เดือน
SELECT
  <<รหัสสินค้า>>                             AS product_id,
  <<รหัสสาขา>>                               AS branch_code,
  FORMAT_DATE('%Y-%m', DATE(<<วันที่ขาย>>))   AS ym,
  SUM(<<จำนวนชิ้น>>)                         AS qty,
  ROUND(SUM(SO_Total_Amount), 2)             AS sales_baht
FROM `YOUR_PROJECT.YOUR_DATASET.SO`
WHERE DATE(<<วันที่ขาย>>) < DATE_TRUNC(CURRENT_DATE('Asia/Bangkok'), MONTH)
  AND Chanel <> 'Project'                    -- Project เป็นยอดก้อน ไม่ใช้ดูความเหมาะกับสาขา
GROUP BY product_id, branch_code, ym;

-- ไฟล์อื่น (product, stock_month, stock_now, display_branch, repeat_order)
-- มาจาก Master สินค้า และชีต Report Inventory Dashboard / Repeat
-- จัดคอลัมน์ให้ตรงกับไฟล์ตัวอย่างในโฟลเดอร์ data_templates/
