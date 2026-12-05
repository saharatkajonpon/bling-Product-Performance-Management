"""
ih_i18n.py : ระบบเปลี่ยนภาษา (ไทย / อังกฤษ) และโหมดมืด/สว่าง (Dark / Light) ของแอป Inventory Health (modules/ih_app.py)

ทำงานฝั่งเบราว์เซอร์ทั้งหมด (MutationObserver + TreeWalker) ไม่ต้องคำนวณฐานข้อมูลใหม่
และจำค่าที่เลือกไว้ใน localStorage (bling-ih-lang / bling-ih-dark)
"""
import json

# พจนานุกรมคำและข้อความคงที่ในทุกหน้าของ Inventory Health
DICT = {
    # --- แถบเมนูซ้าย & หัวข้อกลุ่ม ---
    "ภาพรวม": "Overview",
    "ค้นหาสินค้า": "Product Search",
    "การจัดการข้อมูล": "Data Management",
    "จัดการสินค้า": "Manage Products",
    "อัปโหลดข้อมูล": "Upload Data",
    "ข้อมูล": "Data",
    "ข้อมูล & ER": "Data & ER",
    "ผลวิเคราะห์": "Analytics",
    "Insight": "Insights",
    "KPI & Goal": "KPI & Goal",
    "บทเรียน": "Lessons",
    "AI": "AI",
    "โทนไม้": "Wood",
    "Liquid Glass": "Liquid Glass",
    "ย่อ / ขยายแถบเมนู": "Collapse / expand sidebar",
    "ดูรายละเอียดเพิ่มเติม": "More details",
    "ดูโค้ด Python / SQL ของแต่ละกล่อง": "Inspect Python / SQL code per section",
    "ดูโค้ด": "Inspect code",
    "เต็มจอ": "Fullscreen",
    "ออกจากเต็มจอ (Esc)": "Exit fullscreen (Esc)",
    "เปลี่ยนภาษา / Language": "Switch language (TH / EN)",
    "โหมดมืด / สว่าง": "Dark / Light mode",

    # --- หัวหน้าแต่ละหน้า & คำอธิบาย ---
    "ภาพรวม: ของขาด ของเกิน และต้องทำอะไร": "Overview: Stockouts, Overstock & Actions",
    "ค้นหาสินค้า: ดูทีละตัว": "Product Search: SKU Detail",
    "สินค้าตัวนี้อยู่ Step ไหน เพราะอะไร และต้องทำอะไร": "See which Step this SKU is in, why, and what action to take",
    "จัดการสินค้า: เพิ่ม ดู แก้ ลบ": "Manage Products: Create, Read, Update, Delete",
    "งาน action คนทำ คนอนุมัติ เกณฑ์ และเป้า KPI พร้อมคำสั่ง SQL ที่รันจริง": "Tasks, owners, approvers, thresholds, and KPI targets with live SQL",
    "อัปโหลดยอดขายและสต็อก แล้วคำนวณใหม่": "Upload Sales & Stock and Recalculate",
    "มีแบบฟอร์มให้ และระบบตรวจข้อมูลก่อนนำเข้า": "CSV templates included with pre-import validation",
    "ข้อมูลที่ใช้: ตาราง คีย์ และ ER Diagram": "Database: Tables, Keys & ER Diagram",
    "ฐานข้อมูล MySQL 16 ตาราง เชื่อมกันด้วย Primary Key และ Foreign Key": "16-table MySQL schema connected by Primary & Foreign Keys",
    "Insight: คำถามธุรกิจ สถิติ และแผนทำต่อ": "Insights: Business Questions, Statistics & Action Plan",
    "คนละ 1 เรื่อง และเรื่องที่ทำร่วมกันทั้งกลุ่ม": "Individual and team-wide analytical insights",
    "KPI: ตอนนี้เท่าไร เป้าเท่าไร ภายในเมื่อไร และทำไม": "KPI & Goal: Current, Target, Deadline & Rationale",
    "ติดตามได้ทุกเดือนจากผลที่เก็บไว้ในฐานข้อมูล": "Tracked monthly from saved database snapshots",
    "บทเรียนจากการใช้ Agentic AI": "Lessons from Agentic AI",
    "บทเรียนจากการใช้ Agentic AI และ Version Control": "Lessons from Agentic AI & Version Control",
    "ใช้ AI ช่วยอะไร ตรวจงาน AI อย่างไร และ AI พลาดตรงไหน": "What AI built, how we verified it, and mistakes we caught",

    # --- ตัวกรองหน้าภาพรวม ---
    "เดือน": "Month",
    "หมวดสินค้า": "Category",
    "สถานะสต็อก": "Stock Status",
    "สถานะสินค้า": "Product Status",
    "ทุกหมวด": "All Categories",
    "ทั้งหมด": "All",
    "ของเกิน": "Over Stock",
    "พอดี": "Balanced",
    "ของขาด": "Stock Out",
    "ไม่เคลื่อนไหว": "Inactive",
    "ล้างทั้งหมด": "Clear all",
    "ตัวกรอง:": "Filters:",
    "ทุกสินค้า": "All products",
    "การ์ดตัวเลขไม่กรองตามสถานะ เพื่อให้เห็นภาพรวมเสมอ": "KPI cards ignore status filters to preserve overall context",

    # --- การ์ด KPI 5 ใบ ---
    "มูลค่าสต็อกในคลัง (ทุน)": "Warehouse Stock Value (COI)",
    "มูลค่าสต็อก (ทุน)": "Stock Value (COI)",
    "มูลค่าของเกินในคลัง (ทุน)": "Warehouse Overstock (COI)",
    "ของเกินจริง (ทุน)": "Excess Stock (COI)",
    "สินค้า ACTIVE ที่ของขาด": "ACTIVE Stock Out SKUs",
    "สินค้า ACTIVE ในสต๊อกที่ Balance": "ACTIVE Balanced Stock",
    "สินค้า ACTIVE ที่สต็อกพอดี": "ACTIVE Balanced Stock",
    "กำไรที่สูญเสีย (เดือน) เนื่องจากของขาด": "Lost Profit / Month (Stock Out)",
    "กำไรที่เสีย/เดือน เพราะของขาด": "Lost Profit / Month (Stock Out)",
    "แนวโน้ม 12 เดือน": "12-month trend",
    "ปีก่อน": "Prior year",
    "เทียบปีก่อน": "YoY change",
    "ดีขึ้น": "Better",
    "แย่ลง": "Worse",

    # --- ส่วนสถานการณ์ตอนนี้ (3 การ์ด) ---
    "สถานะเงินในคลัง": "Warehouse Cash Status",
    "Class ของสินค้า": "Product Class",
    "แบ่งตามสถานะสต็อก (Inventory Status) คิดเป็นทุน": "Grouped by Inventory Status (at cost)",
    "ACTIVE = ยังขายอยู่ · Discontinued = เลิกขาย (รวม Clearance)": "ACTIVE = selling · DISCONTINUED = phased out (incl. Clearance)",
    "ACTIVE = ยังขายอยู่ · DISCONTINUED = เลิกขาย (รวม Clearance)": "ACTIVE = selling · DISCONTINUED = phased out (incl. Clearance)",
    "A ขายดี B ปานกลาง C ขายช้า Dead ขายไม่ออก New สินค้าใหม่": "A Fast · B Medium · C Slow · Dead No sales · New <6 mo",
    "ประเภท": "Type",
    "มูลค่า ฿": "Value ฿",
    "จำนวน": "Count",
    "ของเกิน (รวม)": "Over Stock (Total)",
    "เกินในคลัง": "Warehouse excess",
    "เกินจริง": "Excess",
    "ในคลังส่วนที่ไม่เกิน": "Warehouse within target",
    "ต้องมีไว้ขาย": "Needed for sales",
    "ของขาด (รวม)": "Stock Out (Total)",
    "ACTIVE ต้องเติม": "ACTIVE (Restock)",
    "Discontinued ไม่ต้องเติม": "DISCONTINUED (No restock)",
    "DISCONTINUED ไม่ต้องเติม": "DISCONTINUED (No restock)",
    "ของขาด ACTIVE (ต้องเติม)": "Stock Out ACTIVE (Restock)",
    "ของขาด Discontinued (ไม่ต้องเติม)": "Stock Out DISCONTINUED (No restock)",
    "ของขาด DISCONTINUED (ไม่ต้องเติม)": "Stock Out DISCONTINUED (No restock)",
    "สรุป": "Summary",
    "เงิน": "Value",
    "ไม่มีของเกินในตัวกรองนี้": "No overstock in this filter",
    "ไม่มีมูลค่าของเกินในเดือนนี้": "No excess value this month",
    "ไม่มีของกำลังมาในตัวกรองนี้": "No incoming PO in this filter",
    "ไม่มีสินค้า ACTIVE ที่ของขาดในตัวกรองนี้": "No ACTIVE stockout in this filter",
    "ไม่มีข้อมูลในตัวกรองนี้": "No data in this filter",
    "ไม่มีสินค้าในกลุ่มนี้ตามตัวกรอง": "No products in this group for current filter",

    # --- จัด 3 Step และ 5 กลุ่ม ---
    "จัด 3 Step แล้วแบ่งเป็น 5 กลุ่มเพื่อจัดการ": "3-Step Classification into 5 Action Groups",
    "ของขาด · พอดี · ของเกิน · ไม่เคลื่อนไหว": "Stock Out · Balanced · Over Stock · Inactive",
    "ACTIVE · Discontinued": "ACTIVE · DISCONTINUED",
    "A · B · C · Dead · New": "A · B · C · Dead · New",
    "ต้องทำอะไร": "Recommended Action",
    "ใครทำ ใครอนุมัติ วัดด้วย KPI ไหน": "Owner, Approver & KPI",
    "สินค้าทุกตัวผ่าน 3 Stepแล้วได้ action 1 แบบ จึงอยู่ในกลุ่มเดียวเสมอ กดการ์ดเพื่อดูสินค้าในกลุ่มนั้น (ทั้งหน้าจะกรองตามกลุ่ม)":
        "Every SKU goes through 3 Steps into 1 action & 1 group. Click a card to filter.",
    "เติมด่วน": "Urgent Restock",
    "งดสั่ง": "Hold Ordering",
    "ระบายของ": "Clearance / Liquidate",
    "รักษาระดับ": "Maintain Level",
    "ไม่ต้องเติม / ปิดการขาย": "No Restock / Close Out",
    "สั่งเติม Class A ก่อน เรียงตามกำไรที่เสีย สินค้าใหม่ที่เปิดตัวดีสั่งรอบสอง":
        "Restock Class A first by lost profit; reorder strong New launches",
    "งดสั่งใบใหม่จนกว่าสต็อกจะกลับมาพอดี": "Pause new POs until stock returns to balanced range",
    "ระบายของ: ลดราคา ขายยกล็อต หรือตัดจำหน่าย": "Clear stock via markdown, bulk sale, or write-off",
    "สั่งเมื่อถึงจุดสั่งซื้อ ตัวที่ขายช้าไม่สั่งเพิ่ม เฝ้าดูยอดขาย": "Reorder at ROP; hold slow movers and monitor demand",
    "ไม่ลงเงินเพิ่ม ขายแบบสั่งตามออเดอร์ หรือเสนอรุ่นทดแทน": "No new inventory spend; sell-to-order or offer substitutes",
    "คนทำ": "Owner",
    "อนุมัติ": "Approver",
    "คนอนุมัติ": "Approver",
    "วัดผล": "KPI",
    "มาจาก 3 Step (สต็อก → สินค้า → Class)": "From 3 Steps (Stock → Status → Class)",
    "ของเกินรวมกำลังเข้าอยู่ในกลุ่ม": "Total excess (incl. incoming PO) sits in ",

    # --- ตารางสินค้าควรดูก่อน & Heatmap & ของกำลังมา & แนวโน้ม ---
    "ควรดูสินค้าตัวไหนก่อน?": "Priority SKUs to Review First",
    "ของเกินสูงสุด (รวมของกำลังเข้า)": "Highest Excess (incl. Incoming PO)",
    "เงินจมมากสุด (ของเกินจริง)": "Highest Sunk Capital (Excess)",
    "เสียโอกาสขายมากสุด (ACTIVE ที่ของขาด)": "Highest Lost Profit (ACTIVE Stock Out)",
    "8 อันดับแรก เรียงตามทุนส่วนเกินรวมของกำลังเข้า กดแถวเพื่อดูรายละเอียด": "Top 8 by total excess cost (incl. PO). Click a row for details.",
    "8 อันดับแรก เรียงตามกำไรที่เสียต่อเดือน (ถ้าเติมของทันจะได้คืน) กดแถวเพื่อดูรายละเอียด": "Top 8 by monthly lost profit recoverable on restock. Click for details.",
    "สินค้า": "Product",
    "ขาย/เดือน": "Sales/mo",
    "คงเหลือ": "On Hand",
    "กำลังมา": "Incoming",
    "ขายได้อีก (เดือน)": "Cover (mo)",
    "ของเกินรวมกำลังเข้า ฿": "Total Excess ฿",
    "เกินจริง ฿": "Excess ฿",
    "กำไรที่เสีย/เดือน": "Lost Profit/mo",
    "ดูเพิ่มเติม: ที่มาของปัญหาและแนวโน้ม": "Deep Dive: Root Cause & Trends",
    "ของเกินในคลังอยู่ใน Class ไหน?": "Which Class Holds Warehouse Overstock?",
    "แถวคือ Class คอลัมน์คือสถานะสต็อก สีเข้มคือเงินมาก": "Rows = Class, Columns = Stock Status (darker = higher value)",
    "ทุกคอลัมน์ใช้มูลค่าเฉพาะในคลัง คอลัมน์ของเกินแสดงเฉพาะส่วนที่เกิน ตารางแสดงทุก Class และสถานะสต็อก":
        "All columns use warehouse stock cost; Over Stock column shows warehouse excess only.",
    "ของที่สั่งไว้แล้ว กำลังจะไปเพิ่มตรงไหน?": "Where Are Incoming POs Going?",
    "ใบสั่งซื้อซ้ำ (repeat order) ที่ยังไม่เข้าคลัง คิดเป็นทุน แยกตามสถานะสต็อกของสินค้า":
        "Open repeat purchase orders (at cost) grouped by current SKU stock status",
    "ของกำลังมา เป็นของสินค้าที่": "Incoming PO for SKUs that are",
    "เกินอยู่แล้ว": "Already Over Stock",
    "เกินเมื่อรวมกำลังเข้า": "Over Stock with PO",
    "ขาดอยู่": "Stock Out",
    "มูลค่าคลังเปลี่ยนไปอย่างไรในแต่ละเดือน?": "How Does Warehouse Value Change Monthly?",
    "แท่งละ 1 เดือน ความสูงคือมูลค่าคลังทั้งหมด กดปุ่มในการ์ดนี้เพื่อเปลี่ยนการแบ่งสีหรือหน่วย":
        "1 bar per month (total warehouse value). Use toggles to change breakdown or unit.",
    "แบ่งสีตาม": "Color by",
    "แสดงเป็น": "Show as",
    "มูลค่า (ทุน)": "Value (COI)",
    "จำนวน SKU": "SKU Count",
    "ล้าน ฿": "M ฿",
    "หน่วย ล้านบาท (ทุน) · มูลค่าเฉพาะในคลัง": "Unit: Million ฿ (COI) · Warehouse stock only",
    "หน่วย จำนวน SKU": "Unit: SKU count",
    "หมายเหตุ: \"ปีก่อน\" คือเดือนเดียวกันของปีที่แล้ว เดือนย้อนหลังใช้สต็อกต้นเดือนถัดไป และประมาณของกำลังมาจากใบสั่งซื้อซ้ำ เดือนล่าสุดใช้ไฟล์สต็อกสิ้นเดือนจริง":
        "Note: Prior year compares same month last year. Historical months use next-month opening stock & estimated POs; latest month uses actual month-end stock.",

    # --- หน้ารายละเอียดสินค้า (Pop-up) & ค้นหาสินค้า ---
    "ค้นหา": "Search",
    "พิมพ์รหัสหรือชื่อสินค้า ตารางจะกรองทันที": "Type SKU ID or product name to filter instantly",
    "รหัส": "ID",
    "ชื่อ": "Name",
    "หมวด": "Category",
    "สต็อก": "Stock",
    "สถานะ": "Status",
    "ไม่มียอด": "No sales",
    "กดแถวเพื่อเปิดรายละเอียด แล้วกดรูปเพื่อขยาย": "Click a row for details, then click the photo to zoom",
    "สต็อก: ทั้งหมด": "Stock: All",
    "Class: ทั้งหมด": "Class: All",
    "กดรูปเพื่อขยาย": "Click photo to zoom",
    "ยังไม่มีรูป": "No image",
    "ทำไมได้ Class นี้": "Why this Class",
    "ราคาขายจริงเฉลี่ย / กำไรต่อชิ้น": "Avg Realized Price / Unit Profit",
    "กำไรที่เสียต่อเดือน (ถ้าของขาด)": "Lost Profit / Month (if Stock Out)",
    "ไม่มี (ของไม่ขาด)": "None (in stock)",
    "คนทำ → คนอนุมัติ": "Owner → Approver",
    "ยอดขาย 12 เดือน (ชิ้น)": "12-Month Sales (units)",
    "บันทึกว่าทำแล้ว": "Log Completed Action",
    "เสร็จสิ้น": "Completed",
    "สั่งซื้อแล้วกี่ชิ้น": "Ordered qty",
    "จะระบายกี่ชิ้น": "Clearance qty",
    "ยืนยันสั่งซื้อ": "Confirm Order",
    "ยืนยันเริ่มระบาย": "Confirm Clearance",
    "ยืนยันงดสั่ง": "Confirm Hold",
    "ยืนยันรับทราบ": "Acknowledge",
    "หมายเหตุ (ไม่ใส่ก็ได้)": "Note (optional)",
    "วิธี เช่น ลด 30% / ย้ายไปสาขา…": "e.g., 30% off / transfer branch…",

    # --- หน้าจัดการสินค้า (CRUD) ---
    "ดูสถานะ": "Filter status",
    "รอทำ": "To Do",
    "กำลังทำ": "In Progress",
    "เสร็จ": "Done",
    "ไม่ทำ": "Skipped",
    "ใครทำ ใครอนุมัติ": "Owners & Approvers",
    "ใครทำ ใครอนุมัติ (ตาราง inv_action_rule เป็นข้อเสนอของกลุ่ม)": "Owners & Approvers (inv_action_rule team proposal)",
    "หลักคิด: งานที่ใช้เงินเพิ่ม (สั่งของ) ให้หัวหน้าจัดซื้ออนุมัติ ลดราคาให้ผู้จัดการการตลาด เปลี่ยนสถานะสินค้าให้ผู้จัดการหมวด ส่วนตัดจำหน่ายหรือลงทุนสั่งใหม่ให้ผู้บริหารอนุมัติ":
        "Governance: Head of Purchasing approves restock spend; Marketing Manager approves markdowns; Category Manager approves status changes; Executives approve write-offs/re-investment.",
    "ยังไม่มีงาน กดไอคอน + มุมขวาบนเพื่อเพิ่มงาน": "No tasks yet. Click + at top-right to add a task.",
    "เพิ่มงาน (Create)": "Add Task (Create)",
    "แก้ไขงาน (Update)": "Edit Task (Update)",
    "ลบงาน (Delete)": "Delete Task (Delete)",
    "เพิ่มงาน (INSERT)": "Add Task (INSERT)",
    "บันทึกการแก้ไข (UPDATE)": "Save Changes (UPDATE)",
    "ลบงานนี้ (DELETE)": "Delete Task (DELETE)",
    "รหัสสินค้า": "Product ID",
    "คนรับงาน": "Assignee",
    "ชื่อคนรับงาน": "Assignee name",
    "หมายเหตุ": "Note",
    "ไม่ใส่ก็ได้": "Optional",
    "เลือกงาน": "Select task",
    "เช่น L031705": "e.g. L031705",
    "ใส่รหัสสินค้า ระบบจะเลือก action ให้เองตามผล 3 Step · รหัสที่ไม่มีจริงระบบจะไม่ยอม":
        "Enter Product ID; action auto-fills from 3-Step result (invalid IDs rejected by FK).",
    "แก้ข้อมูลของงานที่เลือก แล้วกดบันทึก": "Edit the selected task, then save.",
    "ตรวจรายละเอียดก่อนยืนยัน ระบบจะสำรองงานก่อนลบ": "Review the selected task before confirming. It will be backed up before deletion.",
    "แก้คนทำ / คนอนุมัติ": "Edit Owner / Approver",
    "แก้เกณฑ์ (มีผลเมื่อกดคำนวณ 3 Step ใหม่ในหน้าอัปโหลดข้อมูล)": "Edit Thresholds (apply by recalculating 3 Steps in Upload Data)",
    "แก้เกณฑ์ (มีผลเมื่อกดคำนวณใหม่ในหน้า SQL)": "Edit Thresholds (apply by recalculating in Upload Data)",
    "แก้เป้า KPI": "Edit KPI Targets",
    "บันทึกคนทำ/คนอนุมัติ (UPDATE)": "Save Owner/Approver (UPDATE)",
    "บันทึกเกณฑ์ (UPDATE)": "Save Threshold (UPDATE)",
    "บันทึกเป้า (UPDATE)": "Save Target (UPDATE)",
    "เกณฑ์": "Setting",
    "ค่าใหม่": "New value",
    "เป้า": "Target",
    "ภายใน": "Due",

    # --- หน้าอัปโหลดข้อมูล ---
    "อัปโหลดข้อมูลเดือนใหม่ แล้วคำนวณ": "Upload New Month Data & Recalculate",
    "นำเข้าไฟล์ที่เลือก": "Import Selected Files",
    "คำนวณ 3 Stepใหม่": "Recalculate 3 Steps",
    "คำนวณ 3 Step ใหม่": "Recalculate 3 Steps",
    "1) สินค้าใหม่ (ถ้ามี)": "1) New Products (optional)",
    "2) ยอดขายเดือนใหม่": "2) Monthly Sales",
    "3) สต็อกสิ้นเดือน": "3) Month-End Stock",
    "4) ใบสั่งซื้อ Repeat": "4) Repeat Purchase Orders",
    "5) ของกำลังมาแบบสรุป (ไม่บังคับ)": "5) Incoming PO Summary (optional)",
    "สินค้าใหม่": "New Products",
    "ยอดขายเดือนใหม่": "Monthly Sales",
    "สต็อกสิ้นเดือน": "Month-End Stock",
    "ใบสั่งซื้อ Repeat": "Repeat POs",
    "ของกำลังมา": "Incoming PO",
    "เดือนสต็อก เช่น 2026-11 (ว่าง = ดูจาก updated_at)": "Stock month e.g. 2026-11 (blank = infer from updated_at)",
    "แบบฟอร์ม:": "Templates:",
    "ยอดขายล่าสุดในฐาน:": "Latest sales in DB:",
    "มีสินค้าใหม่ ต้องทำอย่างไร": "How to Handle New Products",
    "ใส่สินค้าใหม่ด้วยไฟล์ (1) ถ้าหมวดยังไม่มีในระบบ ระบบจะไม่รับและบอกแถวที่ผิด":
        "Upload new products via file (1); unknown categories are rejected with row errors.",
    "สินค้าใหม่ที่ยังไม่มีของ ไม่ต้องใส่สต็อก ถ้าสั่งแล้วให้ใส่ในใบสั่งซื้อ (4) จะนับเป็นของกำลังมา ถ้ามีของแล้วใส่ในสต็อก (3) พร้อมทุนต่อชิ้น":
        "If not yet in warehouse, skip stock (3) and add to PO (4) as incoming; once received, add to stock (3) with unit cost.",
    "ครบ 6 เดือนระบบจะจัด A / B / C ให้เองในรอบคำนวณถัดไป":
        "After 6 months, the system automatically assigns A / B / C on the next calculation.",

    # --- หน้าข้อมูล & ER ---
    "บันทึกรูป ER (PNG)": "Save ER Diagram (PNG)",
    "ส่งออกฐานข้อมูล .sql (16 ตาราง)": "Export Database .sql (16 tables)",
    "สำรองทุกตารางเป็น CSV": "Backup All Tables (CSV)",
    "ตารางทั้งหมด คีย์ และจำนวนแถว (นับสดจากฐานข้อมูล)": "All Tables, Keys & Live Row Counts",
    "ตาราง": "Table",
    "เก็บอะไร": "Description",
    "แถว": "Rows",
    "ตารางใหม่ของงานนี้": "New (Inventory Class)",
    "ข้อมูลบริษัท": "Company Core",
    "ฐานข้อมูลมี": "Database has",
    "16 ตาราง": "16 tables",
    "SQL สร้างตารางใหม่ 7 ตาราง (CREATE TABLE พร้อม PK และ FK)": "SQL: Create 7 New Tables (PK & FK)",
    "SQL ตารางข้อมูลบริษัท": "SQL: Company Core Schema",
    "หมวดสินค้า MCH / MCH1 / MCH2": "Product categories (MCH / MCH1 / MCH2)",
    "ปฏิทินเดือน": "Monthly calendar",
    "Class ตามชีตบริษัท (ใช้เทียบความถูกต้อง)": "Company reference Class (benchmark)",
    "ยอดขายรายเดือน": "Monthly sales",
    "สต็อกต้นเดือนย้อนหลัง": "Historical opening stock",
    "สต็อกวันนี้ (สำรอง)": "Current stock snapshot (fallback)",
    "ใบสั่งซื้อซ้ำ (ใช้ประมาณของกำลังมาย้อนหลัง)": "Repeat orders (historical PO estimate)",
    "ทุนต่อชิ้น (แปลงตัวเลขแล้ว)": "Unit cost (anonymized)",
    "เกณฑ์ + เหตุผล": "Settings & rationale",
    "หมวดขายเร็ว/ช้า + จุดแบ่งราคา": "Category speed & price split",
    "สต็อกสิ้นเดือน + ของกำลังมา": "Month-end stock & incoming PO",
    "action 16 แบบ + คนทำ + คนอนุมัติ": "16 action rules, owners & approvers",
    "KPI + เป้า + เหตุผล": "KPIs, targets & rationale",
    "ผลจัด 3 Step ต่อสินค้า ต่อเดือน": "3-Step results per SKU per month",
    "บันทึกงาน action (CRUD)": "Action task log (CRUD)",

    # --- หน้า Insight ---
    "IC-1 เงินจมตรงไหน": "IC-1 Sunk Capital",
    "IC-2 ของขาดเสียกำไร": "IC-2 Stockout Loss",
    "IC-3 สต็อกรายเดือน": "IC-3 Monthly Stock",
    "IC-4 กลุ่มเทียบเล็กไป": "IC-4 Small Peer Group",
    "IC-1 เงินจมอยู่ตรงไหนใน 3 Step และ action ไหนแก้ได้มากที่สุด": "IC-1: Where Is Capital Trapped & Which Action Frees the Most?",
    "IC-2 ของขาดในสินค้าที่ยังขายอยู่ เสียกำไรเท่าไร และถ้าเติมจะได้คืนเท่าไร": "IC-2: ACTIVE Stockout Loss & Recoverable Monthly Profit",
    "IC-3 มูลค่าสต็อกรายเดือน: ตอนยอดขายตก เรายังรับของเข้าต่อหรือไม่": "IC-3: Monthly Stock Inflow vs Sales — Did Ordering Keep Pace?",
    "IC-4 กลุ่มที่ใช้เทียบเล็กเกินไปทำให้ Class เพี้ยน จึงต้องรวมกลุ่ม": "IC-4: Small Peer Groups Distort Class — Why We Merge",
    "จำนวน (ตัว)": "SKUs",
    "ในคลัง ฿M": "Stock ฿M",
    "เกินรวมกำลังเข้า ฿M": "Total Excess ฿M",
    "% ของเกิน": "% Excess",
    "ขายได้อีก เฉลี่ย (เดือน)": "Avg Cover (mo)",
    "แผนทำต่อ": "Action Plan",
    "โค้ด Python ที่สั่งรันไฟล์ SQL": "Python Code Running SQL",
    "ยอดขายที่หาย/เดือน": "Lost Sales/mo",
    "กำไรที่เสียไปแล้ว": "Sunk Lost Profit",
    "กำไรที่ได้คืน/เดือน": "Recoverable Profit/mo",
    "ขาดกี่เดือนเฉลี่ย": "Avg Short (mo)",
    "สต็อกทั้งหมด": "Total Stock",
    "สต็อก A": "Class A Stock",
    "ขายออกทั้งหมด": "Total Sold",
    "ขายออก A": "Class A Sold",
    "รับเข้าทั้งหมด": "Total Inflow",
    "รับเข้า A": "Class A Inflow",
    "ขนาดกลุ่มที่ใช้เทียบ": "Peer Group Size",
    "ทายถูก แบบเดิม (%)": "Accuracy Before (%)",
    "ทายถูก เมื่อรวมกลุ่ม (%)": "Accuracy Merged (%)",
    "ถ้าสุ่มเดา (%)": "Random Baseline (%)",
    "เดือนนี้ใช้กลุ่มเทียบแบบ": "Peer Level Used",
    "จำนวนสินค้า": "SKUs",
    "จัดเป็น A/B/C ได้": "Ranked A/B/C",
    "SQL ติดตาม KPI": "SQL: KPI Tracking",

    # --- หน้า KPI & Goal ---
    "วัดอะไร และทำไมตั้งเป้านี้": "What We Measure & Target Rationale",
    "วัดอะไร": "Metric",
    "ทิศทาง": "Direction",
    "ค่าตั้งต้น": "Baseline",
    "ตอนนี้": "Current",
    "ผล": "Status",
    "ผู้รับผิดชอบ": "Owner",
    "ทำไมตั้งเป้านี้": "Rationale",
    "ยิ่งน้อยยิ่งดี": "Lower is better",
    "ยิ่งมากยิ่งดี": "Higher is better",
    "ถึงเป้าแล้ว": "On Target",
    "ยังไม่ถึง": "Off Target",
    "ติดตามรายเดือน": "Monthly Tracking",
    "แถวละ 1 เดือน": "1 row per month",
    "K1 ของเกินรวมกำลังเข้า ฿M": "K1 Total Excess ฿M",
    "K2 A ของขาด %": "K2 Class A Stockout %",
    "K3 พอดี %": "K3 Balanced %",
    "K4 กำไรที่เสีย ฿M/เดือน": "K4 Lost Profit ฿M/mo",
    "มูลค่าของเกินรวมของกำลังเข้า (ทุน)": "Total Excess Value incl. PO (COI)",
    "ตัวขายดี (Class A ที่เป็น ACTIVE) ที่ของขาด": "ACTIVE Class A Stock Out",
    "กำไรที่เสียต่อเดือนเพราะของขาด (สินค้า ACTIVE)": "Monthly Lost Profit from Stockout (ACTIVE)",
    "ค่าตั้งต้นมาจากข้อมูลจริงเดือน ต.ค. 2569 ค่าตอนนี้คำนวณสดด้วย SQL แก้เป้าได้ในหน้าจัดการข้อมูล":
        "Baselines from Oct 2026 actuals; current values queried live via SQL. Edit targets in Manage Products.",

    # --- หน้า AI ---
    "เราใช้ Agentic AI ทำอะไร": "How We Used Agentic AI",
    "เราตรวจงานของ AI อย่างไร": "How We Verified AI Output",
    "AI พลาดตรงไหน และเราจับได้อย่างไร": "AI Mistakes & How We Caught Them",
    "ขั้นตอน": "Step",
    "สิ่งที่ AI ช่วย": "AI Contribution",
    "วิธี": "Method",
    "สิ่งที่พลาด": "Issue Found",
    "ผลกระทบและวิธีแก้": "Impact & Fix",
    "วิธีทำงาน": "Workflow",
    "ไฟล์ text ที่ระบบเขียน (logs/activity_log.txt 12 บรรทัดล่าสุด)": "System Activity Log (last 12 lines of logs/activity_log.txt)",

    # --- ทีม & action rules ---
    "จัดซื้อ": "Purchasing",
    "การตลาด": "Marketing",
    "ทีมสินค้า": "Merchandising",
    "สาขา": "Branches",
    "จัดซื้อ + การตลาด": "Purchasing + Marketing",
    "จัดซื้อ + ทีมสินค้า": "Purchasing + Merchandising",
    "การตลาด + VM": "Marketing + VM",
    "การตลาด + จัดซื้อ": "Marketing + Purchasing",
    "การตลาด + สาขา": "Marketing + Branches",
    "VM + สาขา": "VM + Branches",
    "ระบบ": "System",
    "หัวหน้าจัดซื้อ": "Head of Purchasing",
    "ผู้จัดการฝ่ายการตลาด": "Marketing Manager",
    "ผู้จัดการหมวดสินค้า": "Category Manager",
    "ผู้จัดการฝ่ายขายหน้าร้าน": "Retail Sales Manager",
    "ผู้บริหาร (ลงทุนสั่งใหม่)": "Executives (Re-investment)",
    "สั่งเติมด่วน และเช็กว่ามีของกำลังมาหรือยัง": "Urgent restock & verify incoming POs",
    "สั่งเติมรอบปกติ": "Regular cycle restock",
    "ไม่เติมสต็อก ขายแบบสั่งตามออเดอร์": "No stock refill; sell-to-order",
    "ดูยอดช่วงเปิดตัวเทียบกับสินค้าในกลุ่ม ถ้าขายดีค่อยสั่งเพิ่ม": "Track launch vs peers; reorder if strong",
    "ปิดการขาย แจ้งสาขา เสนอรุ่นทดแทน": "Close out, notify branches & offer substitute",
    "รักษาระดับ สั่งเมื่อถึงจุดสั่งซื้อ": "Maintain level; reorder at ROP",
    "ไม่สั่งเพิ่ม เฝ้าดูยอดขาย": "Hold orders & monitor sales",
    "ขายราคาปกติจนหมด": "Sell at regular price until sold out",
    "หยุดสั่ง จัดโปรเล็กน้อยหรือขายเป็นชุด และพิจารณาเปลี่ยนเป็น Discontinued": "Hold orders, light promo/bundle & review for DISCONTINUED",
    "หยุดสั่ง จัดโปรเล็กน้อยหรือขายเป็นชุด และพิจารณาเปลี่ยนเป็น DISCONTINUED": "Hold orders, light promo/bundle & review for DISCONTINUED",
    "เปลี่ยนเป็น Discontinued แล้วระบายแบบ #13": "Move to DISCONTINUED & clear via #13",
    "เปลี่ยนเป็น DISCONTINUED แล้วระบายแบบ #13": "Move to DISCONTINUED & clear via #13",
    "ไม่เปิดใบสั่งใหม่จนสต็อกกลับมาพอดี สินค้าใหม่ยังไม่ลดราคา รอดูอีก 3 เดือน": "Hold new POs until balanced; no markdown for 3 months",
    "ลดราคา ขายยกล็อต หรือย้ายตัวโชว์ไปสาขาที่ขายได้ ช่วงเซลปลายปี": "Markdown, bulk sale or transfer display units for year-end sale",
    "ขายราคาปกติ ย้ายตัวโชว์ไปสาขาที่ขายดี": "Sell at regular price; transfer display to top branches",
    "ไม่ต้องทำอะไร (ไม่มีของ ไม่มียอดขาย)": "No action needed (zero stock & zero sales)",
    "ยังมีคนถามหา พิจารณาเปิดขายใหม่ หรือหารุ่นใกล้เคียงมาแทน": "Still in demand; consider relaunch or close substitute",

    # --- แผงดูโค้ด (code_peek) ---
    "ผู้จัดการฝ่ายการตลาด (ลดราคา)": "Marketing Manager (Markdown)",
    "ผู้บริหาร": "Executives",
    "บัญชี (ตัดจำหน่าย)": "Accounting (Write-off)",
    "หมายเหตุ: \"ปีก่อน\" คือเดือนเดียวกันของปีที่แล้ว เดือนย้อนหลังใช้สต็อกต้นเดือนถัดไป และประมาณของกำลังมาจากใบสั่งซื้อซ้ำ เดือนล่าสุดใช้ไฟล์สต็อกและของกำลังมาจริง ส่วนสถานะสินค้าและเวลารอของใช้ค่าปัจจุบันทุกเดือน (ไม่มีประวัติ)":
        "Note: Prior year compares same month last year. Historical months use next-month opening stock & estimated POs; latest month uses actual stock & POs. Product status & lead time use current values.",
    "ทำไมดูแค่สต็อกไม่พอ? (เทียบกลุ่ม SKU ที่ของเหลือเท่ากัน)": "Why Stock Alone Isn't Enough (Equal-Stock SKU Cohort)",
    "รัน SQL ผ่าน Python: ขายได้อีกกี่เดือน": "Run SQL via Python: Months of Stock Cover",
    "ตารางทั้งหมด และไฟล์ SQL": "All Tables & SQL Files",
    "กลุ่มข้อมูล": "SKU Cohort",
    "คงเหลือ 14 ชิ้นเท่ากัน (แนะนำ)": "Exact 14 units in stock (Recommended)",
    "คงเหลือ 10–20 ชิ้น": "10–20 units in stock",
    "คู่เดิม 2 ตัว (L031101 vs L033010)": "Original 2-SKU pair (L031101 vs L033010)",
    "ตัวแทนครบทุกกลุ่ม": "Diverse sample",
    "ดูทั้งหมด": "Show all",
    "0. ข้อมูลดิบ": "0. Raw Data",
    "1. +Step 1 สต็อก": "1. +Step 1 Stock",
    "2. +Step 2 สินค้า": "2. +Step 2 Status",
    "3. +Step 3 Class → Action": "3. +Step 3 Class → Action",
    "เปิด Step 1 →": "Reveal Step 1 →",
    "เปิด Step 2 →": "Reveal Step 2 →",
    "เปิด Step 3 →": "Reveal Step 3 →",
    "กลับไปข้อมูลดิบ ↺": "Reset to Raw Data ↺",
    "คงเหลือ (ตัว)": "On Hand (units)",
    "ขายปกติ/เดือน": "Normal Sales/mo",
    "พอขายอีก (เดือน)": "Cover (months)",
    "Step 1 สต็อก": "Step 1 Stock",
    "Step 2 สินค้า": "Step 2 Status",
    "Step 3 Class": "Step 3 Class",
    "Action ที่ต้องทำ": "Recommended Action",
    "เริ่มจากข้อมูลดิบ (0) แล้วกดไล่เปิดทีละ Step เพื่อให้เห็นว่าทำไมต้องจัด 3 Step ก่อนสั่งงาน":
        "Start from raw stock (0) and reveal each Step to see why 3 Steps are needed before taking action.",
    "SQL ที่รันจริง (ดึงกลุ่ม SKU ที่สต็อกเท่ากันจาก inv_result)": "Live SQL (querying equal-stock SKU cohort from inv_result)",
    "ปิด": "Close",
    "ยังไม่ได้เลือกส่วน": "No section selected",
    "ชี้ที่การ์ด กราฟ หรือตารางบนหน้าจอ": "Hover any card, chart, or table to view its code",
    "โค้ด Python / SQL": "Python / SQL Code",
}

# รูปแบบข้อความที่มีตัวเลขหรือตัวแปรแทรก (จับคู่ด้วย RegExp)
PATTERNS = [
    [r"^ขั้นที่ (\d)/3$", "Step $1/3"],
    [r"^เดือนข้อมูล (.+)$", "Data month $1"],
    [r"^การ์ดมูลค่าเดือนนี้มี ([\d,]+) รุ่นที่มีของแต่ไม่มีทุน จึงยังคิดมูลค่าของรุ่นเหล่านี้ไม่ได้$", "$1 SKUs with stock lack unit cost this month and are excluded from value cards"],
    [r"^สถานการณ์ตอนนี้ · (.+)$", "Current Status · $1"],
    [r"^ค่าตั้งต้น \((.+)\)$", "Baseline ($1)"],
    [r"^เป้าภายใน (.+)$", "Target by $1"],
    [r"^เพิ่มขึ้น ([\d.,]+%)$", "Up $1"],
    [r"^ลดลง ([\d.,]+%)$", "Down $1"],
    [r"^↑ เพิ่มขึ้น ([\d.,]+%)$", "↑ Up $1"],
    [r"^↓ ลดลง ([\d.,]+%)$", "↓ Down $1"],
    [r"^คงที่ ([\d.,]+%)$", "Flat $1"],
    [r"^สั่งซื้อไว้ ยังไม่เข้าคลัง (.+) \(ไม่รวมในตัวเลขนี้\)$", "On-order PO $1 (excluded from this card)"],
    [r"^⚠ ของที่สั่งไว้ ถ้าเข้ามาจะเกินเพิ่มอีก (.+)$", "⚠ Incoming PO adds $1 more excess"],
    [r"^= (.+) ของสต็อกในคลัง (.+)$", "= $1 of warehouse stock $2"],
    [r"^เกินในคลัง (.+) · เกินรวมกำลังเข้า (.+)$", "Warehouse excess $1 · incl. PO $2"],
    [r"^ส่วนที่เกิน (.+) · ส่วนที่ควรมีไว้ขาย (.+)$", "Excess $1 · Needed for sales $2"],
    [r"^รวมในคลัง (.+) จาก ([\d,]+) SKU · จัดสถานะโดยรวมของกำลังเข้า$", "Warehouse total $1 across $2 SKUs · status includes incoming PO"],
    [r"^รวมในคลัง (.+) จาก ([\d,]+) SKU$", "Warehouse total $1 across $2 SKUs"],
    [r"^รวมทั้งหมด (.+) = ตัวเลข K1 หน้า KPI$", "Total $1 = K1 on KPI & Goal page"],
    [r"^เงินในคลัง (.+) เกินในคลัง (.+) \((.+)\)$", "Warehouse $1: excess $2 ($3)"],
    [r"^เงิน ([\d.,]+%) อยู่ใน Class A และ B$", "$1 of stock value is in Class A & B"],
    [r"^ส่วน Dead \(ขายไม่ออก\) มี (.+) และ New \(สินค้าใหม่\) (.+)$", "Dead stock $1 and New launches $2"],
    [r"^ในคลัง (.+)$", "In warehouse $1"],
    [r"^กำลังมา (.+)$", "Incoming PO $1"],
    [r"^ในคลังรวมกับกำลังมา (.+)$", "Warehouse + Incoming $1"],
    [r"^เป็นของกำลังมา ([\d.,]+%)$", "Incoming PO share $1"],
    [r"^ของที่สั่งไว้แล้วกำลังเข้ามาอีก (.+) และ ([\d.,]+%) เป็นสินค้าที่เกินอยู่แล้ว$", "Incoming POs total $1; $2 are for overstock SKUs"],
    [r"^ของเกินรวมกำลังเข้า (.+)$", "Total excess (incl. PO) $1"],
    [r"^ของเกินจริง (.+)$", "Excess $1"],
    [r"^มูลค่าสต็อก (.+)$", "Stock value $1"],
    [r"^กำไรที่เสีย (.+)/เดือน$", "Lost profit $1/mo"],
    [r"^งดสั่ง (.+) \(([\d.,]+%)\)$", "Hold orders $1 ($2)"],
    [r"^และกลุ่มระบายของ (.+) ส่วนกลุ่มเติมด่วน ([\d,]+) (?:ตัว|SKU) ทำให้เสียกำไรเดือนละ (.+)$",
     "and Clearance $1; Urgent Restock ($2 SKUs) loses $3/mo profit"],
    [r"^งานที่สั่งให้ทีมทำ \(([\d,]+) งาน\)$", "Team Action Tasks ($1 tasks)"],
    [r"^ผลค้นหา ([\d,]+) (?:ตัว|SKU) \(แสดง ([\d,]+) (?:ตัว|SKU)แรก เรียงตามเงินของเกินและกำไรที่เสีย\)$",
     "Found $1 SKUs (showing top $2 by excess & lost profit)"],
    [r"^ผลค้นหา ([\d,]+) (?:ตัว|SKU)$", "Found $1 SKUs"],
    [r"^สินค้าในกลุ่ม (.+) \(12 อันดับแรก\)$", "Top 12 SKUs in $1"],
    [r"^เรียงตามเงินที่เกี่ยวข้องมากสุด กดแถวเพื่อดูรายละเอียด กดการ์ดกลุ่มอีกครั้งเพื่อกลับไปดูทุกกลุ่ม$",
     "Sorted by financial impact. Click a row for details or click the group card again to reset."],
    [r"^กลุ่ม (.+) ✕$", "Group: $1 ✕"],
    [r"^≤ ([\d.,]+) ล้านบาท/เดือน$", "≤ $1 M฿/mo"],
    [r"^≤ ([\d.,]+) ล้านบาท$", "≤ $1 M฿"],
    [r"^≤ ([\d.,]+) % ของ A$", "≤ $1% of Class A"],
    [r"^≥ ([\d.,]+) % ของ ACTIVE$", "≥ $1% of ACTIVE"],
    [r"^([0-9,]+) ตัว$", "$1 SKUs"],
    [r"^([0-9,]+) ชิ้น$", "$1 units"],
    [r"^([0-9,]+) เดือน$", "$1 months"],
    [r"^([0-9,]+) แถว$", "$1 rows"],
    [r"^([0-9,]+) ตาราง$", "$1 tables"],
    [r"^✓ บันทึกแล้ว(.*)$", "✓ Saved$1"],
    [r"^✓ ส่งออกแล้ว(.*)$", "✓ Exported$1"],
    [r"^✓ สำรองแล้ว(.*)$", "✓ Backed up$1"],
    [r"^✕ ไม่สำเร็จ(.*)$", "✕ Failed$1"],
    [r"^ไม่สำเร็จ(.*)$", "Failed$1"],
    [r"^ผู้นำเสนอ: (.+) · เดือนข้อมูล (.+)$", "Presenter: $1 · Data month $2"],
    [r"^ของขาด → (.+)$", "Stock Out → $1"],
    [r"^พอดี → (.+)$", "Balanced → $1"],
    [r"^ของเกิน → (.+)$", "Over Stock → $1"],
    [r"^ไม่เคลื่อนไหว → (.+)$", "Inactive → $1"],
    [r"^(.+) → ทุก Class$", "$1 → All Classes"],
    [r"^(.+) · บรรทัด (\d+)$", "$1 · line $2"],
    [r"^แนะนำประมาณ ([\d,]+) ชิ้น ให้พอขายถึงรอบของถัดไป$", "Suggested ~$1 units to cover next cycle"],
    [r"^ตอนนี้ของพอแล้ว ถ้าสั่งเพิ่มให้ใส่จำนวนจริง$", "Stock currently sufficient; enter actual qty if ordering"],
    [r"^([\d.,]+%) ของมูลค่าในคลัง$", "$1 of warehouse stock"],
    [r"^\(([\d.,]+%) ของมูลค่าในคลัง\)$", "($1 of warehouse stock)"],
    [r"^([\d.,]+M) \(([\d.,]+%) ของมูลค่าในคลัง\)$", "$1 ($2 of warehouse stock)"],
    [r"^฿([\d.,]+M) \(([\d.,]+%) ของมูลค่าในคลัง\)$", "฿$1 ($2 of warehouse stock)"],
    [r"^K1 · (.+)$", "K1 · Total Excess incl. PO (COI)"],
    [r"^K2 · (.+)$", "K2 · ACTIVE Class A Stock Out"],
    [r"^K3 · (.+)$", "K3 · ACTIVE Balanced Stock"],
    [r"^K4 · (.+)$", "K4 · Monthly Lost Profit (ACTIVE)"],
    [r"^อยู่ในสินค้า ACTIVE ส่วนสินค้า (?:Discontinued|DISCONTINUED) ยังมีของค้าง (.+) ใน ([\d,]+) (?:ตัว|SKU) \(อีก ([\d,]+) (?:ตัว|SKU)ของหมดแล้ว\)$",
     "is in ACTIVE; DISCONTINUED still holds $1 across $2 SKUs ($3 SKUs out of stock)"],
]

IH_UI_JS = r"""
var D = __DICT__, RX = __PATTERNS__.map(function (p) { return [new RegExp(p[0]), p[1]]; });
var TH = /[\u0e00-\u0e7f]/;
var MOON = '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z"/></svg>';
var SUN = '<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.6M8 12.9v1.6M1.5 8h1.6M12.9 8h1.6M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1"/></svg>';
function one(t) {
  if (Object.prototype.hasOwnProperty.call(D, t)) return D[t];
  for (var i = 0; i < RX.length; i++) if (RX[i][0].test(t)) return t.replace(RX[i][0], RX[i][1]);
  return null;
}
function tr(s) {
  if (!s) return null;
  var norm = s.replace(/\u00a0/g, ' ');
  var t = norm.trim();
  if (!t || !TH.test(t)) return null;
  var r = one(t);
  if (r === null && t.indexOf(' · ') > 0) {
    var changed = false;
    var out = t.split(' · ').map(function (p) {
      var pt = p.trim();
      if (!TH.test(pt)) return pt;
      var q = one(pt);
      if (q !== null) { changed = true; return q; }
      return pt;
    });
    if (changed) r = out.join(' · ');
  }
  if (r === null && t.indexOf(', ') > 0) {
    var c2 = false;
    var out2 = t.split(', ').map(function (p) {
      var pt = p.trim();
      if (!TH.test(pt)) return pt;
      var q = one(pt);
      if (q !== null) { c2 = true; return q; }
      return pt;
    });
    if (c2) r = out2.join(', ');
  }
  if (r !== null && r.indexOf('ทุก Class') >= 0) r = r.replace(/ทุก Class/g, 'All Classes');
  return r === null ? null : norm.replace(t, r);
}
function skipEl(el) {
  return !el || !!el.closest('pre,code,style,script,.ppm-code-store');
}
function walk(root) {
  if (!root) return;
  var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), n;
  while ((n = w.nextNode())) {
    if (skipEl(n.parentElement)) continue;
    if (n.__en !== undefined && n.nodeValue === n.__en) continue;
    var r = tr(n.nodeValue);
    if (r !== null) { n.__th = n.nodeValue; n.__en = r; n.nodeValue = r; }
  }
  root.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(function (i) {
    if (i.__en !== undefined && i.placeholder === i.__en) return;
    var r = tr(i.placeholder);
    if (r !== null) { i.__th = i.placeholder; i.__en = r; i.placeholder = r; }
  });
  root.querySelectorAll('[title]').forEach(function (el) {
    if (skipEl(el)) return;
    if (el.__t_en !== undefined && el.title === el.__t_en) return;
    var r = tr(el.title);
    if (r !== null) { el.__t_th = el.title; el.__t_en = r; el.title = r; }
  });
}
function unwalk(root) {
  if (!root) return;
  var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), n;
  while ((n = w.nextNode())) {
    if (n.__th !== undefined && n.nodeValue === n.__en) n.nodeValue = n.__th;
    delete n.__th; delete n.__en;
  }
  root.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(function (i) {
    if (i.__th !== undefined && i.placeholder === i.__en) i.placeholder = i.__th;
    delete i.__th; delete i.__en;
  });
  root.querySelectorAll('[title]').forEach(function (el) {
    if (el.__t_th !== undefined && el.title === el.__t_en) el.title = el.__t_th;
    delete el.__t_th; delete el.__t_en;
  });
}
var busy = false, watched = new WeakSet();
function watch(s) {
  if (watched.has(s)) return;
  watched.add(s);
  new MutationObserver(function () {
    if (busy || !s.classList.contains('lang-en')) return;
    busy = true;
    try { walk(s); } finally { setTimeout(function () { busy = false; if (s.classList.contains('lang-en')) walk(s); }, 20); }
  }).observe(s, { childList: true, subtree: true, characterData: true });
}
function store(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
function load(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function setLang(s, en) {
  s.classList.toggle('lang-en', en);
  if (en) { watch(s); busy = true; walk(s); setTimeout(function () { busy = false; if (s.classList.contains('lang-en')) walk(s); }, 40); }
  else { unwalk(s); }
  s.querySelectorAll('.ih-lang-btn').forEach(function (b) {
    var sp = b.querySelector('.ih-cl');
    if (sp) sp.textContent = en ? 'ไทย' : 'EN';
    b.classList.toggle('on', en);
  });
}
function setMode(s, dark) {
  s.classList.toggle('theme-dark', dark);
  s.querySelectorAll('.ih-dark-btn').forEach(function (b) {
    var ic = b.querySelector('.ih-ci'), sp = b.querySelector('.ih-cl');
    if (ic) ic.innerHTML = dark ? SUN : MOON;
    if (sp) sp.textContent = dark ? 'Light' : 'Dark';
    b.classList.toggle('on', dark);
  });
}
function shell(el) { return el && el.closest('.ih-shell'); }
return {
  lang: function (b) { var s = shell(b); if (!s) return; var en = !s.classList.contains('lang-en'); setLang(s, en); store('bling-ih-lang', en ? 'en' : 'th'); },
  mode: function (b) { var s = shell(b); if (!s) return; var d = !s.classList.contains('theme-dark'); setMode(s, d); store('bling-ih-dark', d ? 'dark' : 'light'); },
  restore: function (img) {
    var s = shell(img); if (!s) return;
    if (load('bling-ih-dark') === 'dark') setMode(s, true);
    if (load('bling-ih-lang') === 'en') setTimeout(function () { setLang(s, true); }, 250);
  }
};
"""

IH_UI_JS = (IH_UI_JS.replace("__DICT__", json.dumps(DICT, ensure_ascii=False))
            .replace("__PATTERNS__", json.dumps(PATTERNS, ensure_ascii=False)))
