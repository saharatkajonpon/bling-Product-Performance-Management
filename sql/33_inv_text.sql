-- =====================================================================
-- 33_inv_text.sql : ข้อความอธิบาย (เกณฑ์ · เหตุผล KPI · action) ภาษาง่าย
-- รันทุกครั้งที่เปิดโปรแกรม แก้เฉพาะคอลัมน์ข้อความ ไม่แตะตัวเลข คนทำ หรือคนอนุมัติ
-- =====================================================================

UPDATE inv_setting SET label_th = 'Class A: สินค้าที่ขายน้อยกว่าตัวนี้รวมกันได้ตั้งแต่ 51% ของยอดกลุ่ม', why_th = 'ใช้ตามระบบเดิมของฝ่ายการตลาด (MKT) ตัวที่ขายดีกว่าครึ่งกลุ่มถือเป็นตัวหลัก ขาดไม่ได้' WHERE setting_key = 'class_a_pct';
UPDATE inv_setting SET label_th = 'Class B: ได้ตั้งแต่ 21% แต่ไม่ถึง 51% (ต่ำกว่า 21% เป็น C)', why_th = 'ตามระบบเดิม กลุ่มที่ขายได้ปานกลาง' WHERE setting_key = 'class_b_pct';
UPDATE inv_setting SET label_th = 'รับเข้ายังไม่ถึงกี่วัน ถือเป็นสินค้าใหม่ (New) ยังไม่จัด A/B/C', why_th = 'ตามระบบเดิม ขายยังไม่ถึง 6 เดือน ข้อมูลยังน้อยเกินจะตัดสิน' WHERE setting_key = 'new_class_day';
UPDATE inv_setting SET label_th = 'รับเข้ายังไม่ถึงกี่วัน ยังไม่ดูว่าขายสม่ำเสมอหรือไม่', why_th = 'ตามระบบเดิม ยังขายไม่ครบ 12 เดือน ถ้านับเดือนที่ขายได้จะไม่ยุติธรรม' WHERE setting_key = 'new_demand_day';
UPDATE inv_setting SET label_th = 'หมวดขายเร็ว: ขายได้อย่างน้อยกี่เดือนใน 12 เดือน ถือว่าขายดีสม่ำเสมอ', why_th = 'ตามระบบเดิม' WHERE setting_key = 'fast_healthy';
UPDATE inv_setting SET label_th = 'หมวดขายเร็ว: ขายได้อย่างน้อยกี่เดือน ถือว่าขายปกติ', why_th = 'ตามระบบเดิม' WHERE setting_key = 'fast_regular';
UPDATE inv_setting SET label_th = 'หมวดขายเร็ว: ขายได้อย่างน้อยกี่เดือน ถือว่าเริ่มน่าห่วง', why_th = 'ตามระบบเดิม ต่ำกว่านี้ถือว่าแทบไม่ขาย' WHERE setting_key = 'fast_risky';
UPDATE inv_setting SET label_th = 'หมวดขายช้า: ขายได้อย่างน้อยกี่เดือนใน 12 เดือน ถือว่าขายดีสม่ำเสมอ', why_th = 'ตามระบบเดิม ของชิ้นใหญ่อย่างโซฟาหรือเตียงขายไม่ได้ทุกเดือนเป็นเรื่องปกติ' WHERE setting_key = 'slow_healthy';
UPDATE inv_setting SET label_th = 'หมวดขายช้า: ขายได้อย่างน้อยกี่เดือน ถือว่าขายปกติ', why_th = 'ตามระบบเดิม' WHERE setting_key = 'slow_regular';
UPDATE inv_setting SET label_th = 'หมวดขายช้า: ขายได้อย่างน้อยกี่เดือน ถือว่าเริ่มน่าห่วง', why_th = 'ตามระบบเดิม' WHERE setting_key = 'slow_risky';
UPDATE inv_setting SET label_th = 'ของเผื่อของ Class A', why_th = 'ตามระบบเดิม ตัวขายดีถ้าขาดจะเสียลูกค้า จึงเผื่อมากที่สุด' WHERE setting_key = 'ss_a';
UPDATE inv_setting SET label_th = 'ของเผื่อของ Class B', why_th = 'ตามระบบเดิม Class C และ Dead ไม่เผื่อ' WHERE setting_key = 'ss_b';
UPDATE inv_setting SET label_th = 'มีเกินที่ต้องมีได้อีกกี่เดือน ยังถือว่าพอดี', why_th = 'ตามระบบเดิม รอบสั่งของห่างกันประมาณ 1-2 เดือน' WHERE setting_key = 'band_month';
UPDATE inv_setting SET label_th = 'เวลารอของ (Lead Time) ที่ใช้ เมื่อสินค้าไม่มีข้อมูล', why_th = 'ตามระบบเดิม เป็นเวลาเฉลี่ยตั้งแต่สั่งจนของเข้าคลัง' WHERE setting_key = 'lead_default';
UPDATE inv_setting SET label_th = 'กลุ่มที่ใช้เทียบต้องมีสินค้าอย่างน้อยกี่ตัว', why_th = 'จากการทดสอบย้อนหลัง กลุ่ม 5-9 ตัวทายถูกเพิ่มจาก 65% เป็น 88% เมื่อรวมเป็นกลุ่มใหญ่ขึ้น ส่วนกลุ่ม 10 ตัวขึ้นไปทายถูก 85% อยู่แล้ว' WHERE setting_key = 'min_peer';
UPDATE inv_setting SET label_th = 'ตัดเดือนที่ยอดสูงหรือต่ำผิดปกติออกกี่ส่วน ก่อนหาค่าเฉลี่ย', why_th = 'ตามระบบเดิม ตัดเดือนที่มียอดโปรเจกต์ก้อนใหญ่ และเดือนที่ของขาดจนขายไม่ได้' WHERE setting_key = 'trim_pct';
UPDATE inv_kpi_target SET why_th = 'ต้องลดประมาณ 15 ล้านใน 3 เดือน ของเกินที่ระบายได้ทันที (action #10, #11, #13 คือ Class C, Dead และสินค้า Discontinued) มี 19.2 ล้าน ตั้งใจระบายให้ได้ราว 3 ใน 4 ในช่วงเซลปลายปี ส่วนของเกินในตัวขายดี (action #9 รวม 56.4 ล้าน) จะค่อย ๆ ลดเองเมื่องดสั่งใบใหม่ เพราะใบที่ส่งออกไปแล้วเลื่อนไม่ได้' WHERE kpi_code = 'K1';
UPDATE inv_kpi_target SET why_th = 'ตอนนี้ขาด 43 จาก 302 ตัว และไม่มีตัวไหนมีของกำลังมาเลย ตั้งเป้าลดลงครึ่งหนึ่งก่อน เพราะรอของ 2.5 เดือน ถ้าสั่งต้น พ.ย. ของจะถึงราวกลาง ม.ค. ไม่ตั้งเป็น 0 เพราะบางโรงงานส่งช้ากว่ากำหนด' WHERE kpi_code = 'K2';
UPDATE inv_kpi_target SET why_th = 'ตอนนี้พอดี 64 จาก 991 ตัว และประมาณ 1 ใน 3 ของสินค้าที่เกิน เกินไม่ถึง 5 เดือน ถ้างดสั่งตาม action #9 จะกลับมาพอดีเองภายใน มี.ค. (รอของ 2.5 เดือน บวกช่วงพอดี 2 เดือน) ตั้งไว้ที่ 15% เผื่อบางตัวกลายเป็นของขาดแทน' WHERE kpi_code = 'K3';
UPDATE inv_kpi_target SET why_th = 'ตอนนี้เสีย 0.67 ล้านต่อเดือน มาจากสินค้าใหม่ 0.47 ล้าน Class A 0.14 ล้าน และ Class B 0.06 ล้าน ถ้าเติม A ได้ครึ่งหนึ่ง และสั่งสินค้าใหม่ที่เปิดตัวดีได้ครึ่งหนึ่ง จะเหลือราว 0.38 ล้าน จึงตั้งเป้า 0.40 ล้าน และจะเห็นผลเร็วสุดเมื่อของรอบใหม่เข้าใน ม.ค.' WHERE kpi_code = 'K4';
UPDATE inv_action_rule SET action_th = 'สั่งเติมด่วน และเช็กว่ามีของกำลังมาหรือยัง' WHERE rule_no = 1;
UPDATE inv_action_rule SET action_th = 'ดูยอดช่วงเปิดตัวเทียบกับสินค้าในกลุ่ม ถ้าขายดีค่อยสั่งเพิ่ม' WHERE rule_no = 4;
UPDATE inv_action_rule SET action_th = 'ไม่สั่งเพิ่ม เฝ้าดูยอดขาย' WHERE rule_no = 7;
UPDATE inv_action_rule SET action_th = 'งดสั่งใบใหม่จนกว่าสต็อกจะกลับมาพอดี' WHERE rule_no = 9;
UPDATE inv_action_rule SET action_th = 'หยุดสั่ง จัดโปรเล็กน้อยหรือขายเป็นชุด และพิจารณาเปลี่ยนเป็น Discontinued' WHERE rule_no = 10;
UPDATE inv_action_rule SET action_th = 'เปลี่ยนเป็น Discontinued แล้วระบายแบบ #13' WHERE rule_no = 11;
UPDATE inv_action_rule SET action_th = 'ระบายของ: ลดราคา ขายยกล็อต หรือตัดจำหน่าย' WHERE rule_no = 13;
UPDATE inv_action_rule SET action_th = 'ไม่ต้องทำอะไร (ไม่มีของ ไม่มียอดขาย)' WHERE rule_no = 15;
UPDATE inv_action_rule SET action_th = 'ยังมีคนถามหา พิจารณาเปิดขายใหม่ หรือหารุ่นใกล้เคียงมาแทน' WHERE rule_no = 16;
UPDATE inv_kpi_target SET kpi_name = 'ตัวขายดี (Class A ที่เป็น ACTIVE) ที่ของขาด' WHERE kpi_code = 'K2';
UPDATE inv_kpi_target SET kpi_name = 'สินค้า ACTIVE ที่สต็อกพอดี' WHERE kpi_code = 'K3';
UPDATE inv_kpi_target SET kpi_name = 'กำไรที่เสียต่อเดือนเพราะของขาด (สินค้า ACTIVE)' WHERE kpi_code = 'K4';
