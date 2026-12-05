-- เปิดดูตารางในฐาน product_health_real
-- กด Ctrl+Shift+Enter (สายฟ้าตัวแรก) = รันทั้งไฟล์ ผลแต่ละตารางจะแยกเป็นแท็บ Result 1, 2, 3 ... ด้านล่าง
-- หรือคลิกที่บรรทัดคำสั่งเดียว แล้วกด Ctrl+Enter = รันเฉพาะคำสั่งนั้น
USE product_health_real;

-- 1) รายชื่อทุกตาราง + จำนวนแถว (ใช้ COUNT จริงสำหรับตารางหลัก ดูหัวข้อ 2)
SELECT table_name AS ตาราง, table_rows AS แถวโดยประมาณ
FROM information_schema.tables
WHERE table_schema = 'product_health_real'
ORDER BY table_name;

-- 2) ตารางหลักของ Inventory Class (ตาม ER Diagram)
SELECT * FROM product          LIMIT 20;   -- สินค้า (PK product_id)
SELECT * FROM calendar         LIMIT 20;   -- เดือน (PK month_no)
SELECT * FROM sales_month      LIMIT 20;   -- ยอดขายรายเดือน (FK product_id, month_no)
SELECT * FROM inv_stock_month  LIMIT 20;   -- สต็อกสิ้นเดือน + ของกำลังเข้า
SELECT * FROM repeat_order     LIMIT 20;   -- ใบสั่งซื้อ / ของกำลังมา
SELECT * FROM inv_action_rule  LIMIT 20;   -- กติกา 3 Step -> Action
SELECT * FROM inv_result       LIMIT 20;   -- ผลคำนวณ (พอขายอีกกี่เดือน, กลุ่ม, Action)
SELECT * FROM inv_action_log   ORDER BY log_id DESC LIMIT 20;   -- งานที่บันทึกจากแอป (CRUD)

-- 3) นับแถวจริงของตารางหลัก
SELECT 'product' AS ตาราง, COUNT(*) AS แถว FROM product
UNION ALL SELECT 'sales_month',     COUNT(*) FROM sales_month
UNION ALL SELECT 'inv_stock_month', COUNT(*) FROM inv_stock_month
UNION ALL SELECT 'repeat_order',    COUNT(*) FROM repeat_order
UNION ALL SELECT 'inv_result',      COUNT(*) FROM inv_result
UNION ALL SELECT 'inv_action_log',  COUNT(*) FROM inv_action_log;
