-- =====================================================================
-- ดึงข้อมูลจาก BigQuery ตาราง SO -> CSV สำหรับนำเข้าระบบ (อ่านอย่างเดียว)
-- รันใน BigQuery โดยเลือกโปรเจกต์ lifestyle-mkt (โปรเจกต์ที่เรามีสิทธิ์รัน query)
-- ไม่ดึง: ข้อมูลลูกค้า (Customer_*, Member*, Birthday, Gender, Age, ZipCode ...), กำไร/ต้นทุน (Profit, GP, COI), เลขบิลรายใบ
-- ไม่เอาเดือนที่ยังไม่จบ · Chanel = 'Project' คือยอดงาน Project
-- =====================================================================

-- [1] sales_month.csv : สินค้า x เดือน
SELECT UPPER(TRIM(CAST(Product_Code AS STRING)))            AS product_id,
       FORMAT_DATE('%Y-%m', SO_Date)                         AS ym,
       SUM(IFNULL(Order_QTY, 0))                             AS qty,
       ROUND(SUM(IFNULL(SO_Total_Amount, 0)), 2)             AS sales_baht,
       SUM(IF(Chanel = 'Project', IFNULL(Order_QTY, 0), 0))  AS project_qty,
       ROUND(SUM(IFNULL(SAFE_CAST(TotalNormalPrice AS FLOAT64), 0)), 2) AS normal_price_baht,
       SUM(IF(NULLIF(TRIM(CAST(Main_Promotion_Name AS STRING)), '') IS NOT NULL, IFNULL(Order_QTY, 0), 0)) AS promo_qty,
       COUNT(DISTINCT SO_No)                                 AS bills   -- นับจำนวนบิลอย่างเดียว ไม่ส่งเลขบิล
FROM `YOUR_PROJECT.YOUR_DATASET.SO`
WHERE Product_Code IS NOT NULL
  AND SO_Date < DATE_TRUNC(CURRENT_DATE('Asia/Bangkok'), MONTH)
GROUP BY product_id, ym
HAVING qty <> 0 OR sales_baht <> 0
ORDER BY product_id, ym;

-- [2] sales_branch_month.csv : สินค้า x สาขา x เดือน (ไม่รวม Project เพราะเป็นยอดก้อน)
SELECT UPPER(TRIM(CAST(Product_Code AS STRING))) AS product_id,
       UPPER(TRIM(Branch_Code))                  AS branch_code,
       FORMAT_DATE('%Y-%m', SO_Date)             AS ym,
       SUM(IFNULL(Order_QTY, 0))                 AS qty,
       ROUND(SUM(IFNULL(SO_Total_Amount, 0)), 2) AS sales_baht
FROM `YOUR_PROJECT.YOUR_DATASET.SO`
WHERE Product_Code IS NOT NULL AND Branch_Code IS NOT NULL
  AND IFNULL(Chanel, '') <> 'Project'
  AND SO_Date < DATE_TRUNC(CURRENT_DATE('Asia/Bangkok'), MONTH)
GROUP BY product_id, branch_code, ym
HAVING qty > 0
ORDER BY product_id, branch_code, ym;

-- [3] product_master.csv : ข้อมูลสินค้า (ค่าล่าสุดของแต่ละรหัส) + เดือนที่ขายครั้งแรก
SELECT product_id, product_name, mch, mch1, mch2, product_status, normal_price, first_ym, last_ym
FROM (
  SELECT UPPER(TRIM(CAST(Product_Code AS STRING))) AS product_id,
         Product_Name AS product_name, MCH AS mch, MCH1 AS mch1, MCH2 AS mch2,
         Product_Status AS product_status,
         SAFE_CAST(Normal_Price AS FLOAT64) AS normal_price,
         FORMAT_DATE('%Y-%m', MIN(SO_Date) OVER (PARTITION BY UPPER(TRIM(CAST(Product_Code AS STRING))))) AS first_ym,
         FORMAT_DATE('%Y-%m', MAX(SO_Date) OVER (PARTITION BY UPPER(TRIM(CAST(Product_Code AS STRING))))) AS last_ym,
         ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(CAST(Product_Code AS STRING))) ORDER BY SO_Date DESC) AS rn
  FROM `YOUR_PROJECT.YOUR_DATASET.SO`
  WHERE Product_Code IS NOT NULL
)
WHERE rn = 1
ORDER BY product_id;

-- [4] branch.csv : สาขา (ชื่อที่ใช้บ่อยที่สุดต่อรหัส)
SELECT branch_code, branch_name, rows_n
FROM (
  SELECT branch_code, branch_name, rows_n,
         ROW_NUMBER() OVER (PARTITION BY branch_code ORDER BY rows_n DESC) AS rn
  FROM (
    SELECT UPPER(TRIM(Branch_Code)) AS branch_code, Branch AS branch_name, COUNT(*) AS rows_n
    FROM `YOUR_PROJECT.YOUR_DATASET.SO`
    WHERE Branch_Code IS NOT NULL
    GROUP BY 1, 2
  )
)
WHERE rn = 1
ORDER BY rows_n DESC;
