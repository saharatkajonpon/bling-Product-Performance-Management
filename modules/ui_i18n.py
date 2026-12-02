"""
ui_i18n.py : ปุ่มเปลี่ยนภาษา (ไทย ↔ อังกฤษ) และโหมดมืด/สว่าง ของแอป (ทำงานฝั่งเบราว์เซอร์ทั้งหมด ไม่ต้องรันโค้ดใหม่)

ภาษาอังกฤษ: แปล "ข้อความหน้าจอ" ที่ตรงกับพจนานุกรม DICT / รูปแบบ PATTERNS ด้านล่างแบบทั้งข้อความ
  ข้อความยาวที่ไม่มีในพจนานุกรม (เช่น คำอธิบายใน Insight) จะคงเป็นภาษาไทย ไม่แปลครึ่งๆ กลางๆ
  อยากแปลเพิ่ม: เติมคู่ "ไทย": "English" ลงใน DICT ได้เลย
จำค่าที่เลือกไว้ในเบราว์เซอร์ (localStorage) เปิดแอปครั้งหน้าจะกลับมาเป็นค่าเดิม
"""
import json

DICT = {
    # เมนูและหัวหน้า
    "ภาพรวม": "Overview", "ข้อมูล": "Data", "สินค้า": "Products", "ราคาโปร": "Promo prices",
    "ความคิดเห็น": "Feedback", "ภาพรวมสินค้า": "Product overview", "ข้อมูลของเรา": "Our data",
    "ราคาโปรโมชั่น": "Promotional prices", "เกี่ยวกับหน้านี้": "About this page", "นับอย่างไร": "How it is counted",
    "คิดมูลค่าอย่างไร": "How value is calculated", "วิธีใช้": "How to use", "รายละเอียด": "Details",
    "ไฟล์แผน": "Plan file", "คอลัมน์ในไฟล์": "File columns", "ดาวคิดอย่างไร": "How stars work",
    "ทำไมใช้ราคาขายจริง": "Why actual selling price",
    "วิธีคำนวณ": "Calculations", "ใช้ตัดสินใจอะไร": "Business decision", "อ่านวิธีคิด": "See the calculation",
    "ประวัติการสั่งซื้อ": "Order history",
    # คำแนะนำ
    "ดัน": "Push", "จับตา": "Watch", "หยุด": "Stop", "เคลียร์": "Clear", "เลิกขายแล้ว": "Discontinued",
    "ยอดเริ่มตกผิดปกติ": "Sales dropping abnormally", "ทำยอดขายไม่ถึง 1% ของยอดทั้งหมด": "Under 1% of total sales",
    "เติมของ": "Restock", "โปรโมตต่อ": "Keep promoting", "หาสาเหตุก่อนตัดสินใจ": "Find the cause first",
    "ขายต่อ · เติมเฉพาะที่ของไม่พอ": "Keep selling · Reorder only when stock is low",
    "ไม่สั่งเพิ่ม": "Do not reorder", "ลดราคา": "Discount", "ระบายของ": "Clear stock",
    "การ์ด": "Cards", "กราฟวงกลม": "Pie chart", "ตาราง": "Table", "กราฟ": "Chart",
    # ชื่อกลุ่มใหม่ (ค่าเดิมในฐานข้อมูล: ดัน / จับตา / หยุด / เคลียร์)
    "ขายดี": "Selling well", "ยอดตก": "Sales dropping", "ต้องจับตา": "Watch list", "ขายน้อย": "Slow sellers", "ของค้าง": "Overstock",
    "หลุดจากขายดี": "Dropped from Selling well", "สินค้า 4 กลุ่ม": "4 product groups",
    "คลิกกลุ่มเพื่อดูรายชื่อ": "Click a group to see the list", "ของค้างอยู่หมวดไหน": "Where the overstock is",
    "มูลค่าของค้าง · เริ่มระบายจากบนสุด": "Overstock value · start from the top",
    "เงินจม (ต้นทุน) · เริ่มระบายจากบนสุด": "Cash tied up (cost) · start from the top",
    # กล่องหน้าภาพรวม
    "เงินจมมากที่สุด · ระบายก่อน": "Most cash tied up · clear first",
    "เงินจมมากที่สุด (ต้นทุน) · ระบายก่อน": "Most cash tied up (cost) · clear first",
    "มูลค่าของค้างมากที่สุด · ระบายก่อน": "Highest stuck-stock value · clear first",
    "ของจะขาด · สั่งก่อน": "Running out · order first",
    "5 หมวดที่ของค้างมากที่สุด · เริ่มระบายจากหมวดบนสุด": "Top 5 categories with stuck stock · start from the top",
    "ลองลดราคา": "Try a discount", "สั่งเพิ่ม": "Reorder", "ของหมดแล้ว": "Out of stock",
    "ยังไม่เคยลดเกิน 20%": "Never discounted over 20%", "เคยลดแล้วขายได้มากขึ้น": "Sold more after discount",
    "เคยลดแล้วยอดไม่เพิ่ม": "No lift after discount", "จัดชุด / ย้ายไปโชว์สาขาอื่น": "Bundle / move display",
    # หน้าสินค้า
    "ค้นหาชื่อ หรือรหัสสินค้า แล้วกด Enter": "Search name or product code, then Enter",
    "ยอดขายมากสุด": "Top sales", "ดาวมากสุด": "Most stars", "สต็อกมากสุด": "Most stock",
    "ของค้างนานสุด": "Longest stock cover", "ของในคลังมากสุด": "Most stock", "ขายได้/เดือน": "Sales/mo", "ในคลัง": "In stock", "ขายหมดใน (เดือน)": "Cover (mo)", "ขายได้เฉลี่ย/เดือน": "Avg sales/mo", "ชื่อ ก–ฮ / A–Z": "Name A–Z", "ทั้งหมด": "All",
    "มีสต็อก": "In stock", "มีตัวโชว์": "On display", "มี Repeat": "Has repeat order", "มีโปรโมชั่น": "On promotion",
    "แสดงทั้งหมด (รวมที่ไม่มีของ)": "Show all (incl. no stock)", "คำแนะนำ: ทั้งหมด": "Recommendation: all",
    "คำแนะนำ": "Recommendation", "ทุกหมวด": "All categories", "ทุกดาว": "All stars", "ล้างตัวกรอง": "Clear filters",
    "หน้าแรก": "First", "‹ ก่อนหน้า": "‹ Prev", "ถัดไป ›": "Next ›", "หน้าสุดท้าย": "Last",
    "ราคา": "Price", "ขาย / เดือน": "Sales / month", "ต้นทุน COI": "Cost (COI)", "หมด": "Out of stock",
    "ดาว": "Stars", "ขาย/ด.": "Sales/mo", "สต็อก": "Stock", "ตัวโชว์": "Display", "พอขาย (ด.)": "Cover (mo)",
    # หน้าราคาโปร / ความคิดเห็น
    "ทุกรอบโปร": "All promo rounds", "กำลังใช้": "Active", "ยังไม่เริ่ม": "Upcoming", "หมดแล้ว": "Ended",
    "ราคาโปรทั้งหมด": "All promo prices", "กำลังใช้วันนี้": "Active today", "ลดหนัก": "Deep discount",
    "นำเข้าไฟล์ราคาโปร": "Import promo file", "ไฟล์ตัวอย่าง (CSV)": "Sample file (CSV)",
    "นำเข้าราคาโปรจากไฟล์": "Import promo prices from a file", "กรองราคาโปร": "Filter promos",
    "ดูเพิ่มเติม": "See more", "ย่อกลับ": "Show less", "เพิ่มสินค้า": "Add product", "เพิ่มสินค้าใหม่": "New product",
    "รหัสสินค้า": "Product ID", "ชื่อสินค้า": "Product name", "หมวดสินค้า": "Category", "สถานะ": "Status",
    "บันทึกสินค้า": "Save product", "ยกเลิก": "Cancel", "สต็อกในคลัง": "Warehouse stock",
    "ตัวโชว์ทุกสาขา": "Display units (all stores)", "สั่งแล้วรอเข้า (Repeat)": "On order (Repeat)",
    "SQL ที่ใช้ในหน้านี้": "SQL used on this page", "ปิด": "Close",
    "OTHER (สถานะอื่น)": "OTHER (other status)", "ORDER (สั่งผลิตตามออเดอร์)": "ORDER (made to order)",
    "Class ในชีตบริษัท": "Class in company sheet",
    "ราคาโปรตามตัวกรอง · คลิกชื่อสินค้าเพื่อเปิด": "Promo prices (filtered) · click a product to open",
    "ดู SQL ของ CRUD นี้": "View SQL for this CRUD", "ความเห็นทั้งหมด": "All feedback", "เห็นด้วย": "Agree",
    "ไม่เห็นด้วย": "Disagree", "ทุกทีม": "All teams", "จากทุกทีม": "From all teams",
    "คำแนะนำใช้ได้": "Recommendation works", "ต้องดูเกณฑ์ใหม่": "Review the rules",
    "คำแนะนำไหนที่ทีมไม่เห็นด้วยบ่อย": "Recommendations the team disagrees with most",
    "ความเห็นล่าสุด · คลิกแถวเพื่อเปิดสินค้า": "Latest feedback · click a row to open the product",
    "แก้": "Edit", "ลบ": "Delete", "ยืนยันลบ": "Confirm delete", "ไม่ลบ": "Keep",
    # หน้าข้อมูล
    "ข้อมูลหลัก": "Master data", "รายการเคลื่อนไหว": "Transactions", "ผลวิเคราะห์": "Analysis results",
    "ข้อมูลจากทีม": "Team input", "ข้อมูลลับ": "Confidential", "เก็บอะไร": "Contents", "แถว": "Rows",
    "คีย์หลัก (PK)": "Primary key (PK)", "เชื่อมไปที่ (FK)": "Foreign key (FK)",
    # Insight
    "เคลียร์ของค้าง": "Clear stuck stock", "ส่วนลด": "Discounts", "ย้ายตัวโชว์": "Move displays",
    "ทดสอบย้อนหลัง": "Backtest", "ของขาด": "Stockouts", "หลุดจากดัน": "Dropped from Push", "สินค้าใหม่": "New products",
    "สรุปและแผนทำต่อ (เรียงตามลำดับที่ควรทำ)": "Summary & action plan (in priority order)",
    "✓ คำนวณครบทั้ง 7 ข้อแล้ว กดดูได้ทันที": "✓ All 7 insights ready",
    # ทั่วไป
    "ข้อมูลปิดชื่อแล้ว": "Anonymized data", "ข้อมูลจริงของบริษัท · ห้ามแชร์": "Company data · do not share",
    "เชื่อม MySQL สำเร็จ": "MySQL connected",
}

# รูปแบบที่มีตัวเลข (ทั้งข้อความต้องตรงรูปแบบ)
PATTERNS = [
    [r"^ทั้งหมด ([\d,]+)$", "All $1"],
    [r"^สินค้า JYSK ([\d,]+)$", "JYSK products $1"],
    [r"^สินค้าที่ต้องดูแล ([\d,]+) ตัว$", "Products to manage: $1"],
    [r"^([\d,.]+) ตัว$", "$1 items"],
    [r"^ตัว$", "items"],
    [r"^([\d,.]+) ชิ้น$", "$1 pcs"],
    [r"^รายการ$", "items"],
    [r"^([\d,]+) รายการ$", "$1 items"],
    [r"^แสดง (.+)$", "showing $1"],
    [r"^หน้า (.+)$", "page $1"],
    [r"^ทำยอดขาย (\d+)% ของยอดทั้งหมด$", "$1% of total sales"],
    [r"^ทำยอดขายแค่ (\d+)% ของยอดทั้งหมด$", "Only $1% of total sales"],
    [r"^มูลค่าของค้าง (\d+)% ของคลังทั้งหมด$", "Stuck stock = $1% of inventory value"],
    [r"^ของพอขายอีก ([\d.]+) เดือน$", "Stock covers $1 months"],
    [r"^฿([\d,.]+) ล้าน$", "฿$1M"],
    [r"^/เดือน$", "/month"],
    [r"^โชว์$", "Display"],
    [r"^โชว์ ([\d,]+)$", "Display $1"],
    [r"^พอขาย (.+) ด\.$", "Covers $1 mo"], [r"^ของที่มีขายได้อีก ([\d.,]+) เดือน$", "Stock covers $1 months"],
    [r"^ราคาโปร$", "Promo price"],
    [r"^% กำไร (.+)$", "Margin $1"],
    [r"^กำไร$", "Profit"],
    [r"^ข้อมูลถึง (.+)$", "Data up to $1"],
    [r"^สินค้า ([\d,]+) รายการ$", "$1 products"],
    [r"^(★+) ขึ้นไป$", "$1 and up"],
    [r"^ตัว · (\d+)%$", "items · $1%"],
    [r"^ทำไมอยู่กลุ่ม \"(.+)\"$", "Why this group"],
]

UI_JS = r"""
var D = __DICT__, RX = __PATTERNS__.map(function (p) { return [new RegExp(p[0]), p[1]]; });
var TH = /[฀-๿]/;
function one(t) {
  if (Object.prototype.hasOwnProperty.call(D, t)) return D[t];
  for (var i = 0; i < RX.length; i++) if (RX[i][0].test(t)) return t.replace(RX[i][0], RX[i][1]);
  return null;
}
function tr(s) {
  s = s.replace(/\u00a0/g, ' ');                 // ipywidgets ใช้ช่องว่างแบบ NBSP ในตัวเลือก
  var t = s.trim();
  if (!t || !TH.test(t)) return null;
  var r = one(t);
  if (r === null && t.indexOf(' · ') > 0) {               // แปลทีละท่อนเฉพาะเมื่อแปลได้ครบทุกท่อน
    var ok = true, out = t.split(' · ').map(function (p) {
      p = p.trim(); if (!TH.test(p)) return p; var q = one(p); if (q === null) ok = false; return q;
    });
    if (ok) r = out.join(' · ');
  }
  return r === null ? null : s.replace(t, r);
}
function walk(root) {
  var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), n;
  while ((n = w.nextNode())) {
    if (n.__en !== undefined && n.nodeValue === n.__en) continue;
    var r = tr(n.nodeValue);
    if (r !== null) { n.__th = n.nodeValue; n.__en = r; n.nodeValue = r; }
  }
  root.querySelectorAll('input[placeholder]').forEach(function (i) {
    if (i.__en !== undefined && i.placeholder === i.__en) return;
    var r = tr(i.placeholder); if (r !== null) { i.__th = i.placeholder; i.__en = r; i.placeholder = r; }
  });
}
function unwalk(root) {
  var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), n;
  while ((n = w.nextNode())) {
    if (n.__th !== undefined && n.nodeValue === n.__en) n.nodeValue = n.__th;
    delete n.__th; delete n.__en;
  }
  root.querySelectorAll('input[placeholder]').forEach(function (i) {
    if (i.__th !== undefined && i.placeholder === i.__en) i.placeholder = i.__th;
    delete i.__th; delete i.__en;
  });
}
var busy = false, watched = new WeakSet();
function watch(s) {
  if (watched.has(s)) return; watched.add(s);
  new MutationObserver(function () {
    if (busy || !s.classList.contains('lang-en')) return;
    busy = true; try { walk(s); } finally { setTimeout(function () { busy = false; walk(s); }, 0); }
  }).observe(s, { childList: true, subtree: true, characterData: true });
}
function store(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
function load(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function setLang(s, en) {
  s.classList.toggle('lang-en', en);
  if (en) { watch(s); busy = true; walk(s); setTimeout(function () { busy = false; }, 0); } else unwalk(s);
  s.querySelectorAll('.ppm-lang span').forEach(function (x) { x.textContent = en ? 'ไทย' : 'EN'; });
}
function setMode(s, dark) {
  s.classList.toggle('theme-dark', dark);
  s.querySelectorAll('.ppm-mode span').forEach(function (x) { x.textContent = dark ? 'Light' : 'Dark'; });
}
function shell(el) { return el && el.closest('.ppm-shell'); }
return {
  lang: function (b) { var s = shell(b); if (!s) return; var en = !s.classList.contains('lang-en'); setLang(s, en); store('bling-lang', en ? 'en' : 'th'); },
  mode: function (b) { var s = shell(b); if (!s) return; var d = !s.classList.contains('theme-dark'); setMode(s, d); store('bling-mode', d ? 'dark' : 'light'); },
  restore: function (img) {
    var s = shell(img); if (!s) return;
    if (load('bling-mode') === 'dark') setMode(s, true);
    if (load('bling-lang') === 'en') setTimeout(function () { setLang(s, true); }, 300);
  }
};
"""
UI_JS = (UI_JS.replace("__DICT__", json.dumps(DICT, ensure_ascii=False))
         .replace("__PATTERNS__", json.dumps(PATTERNS, ensure_ascii=False)))
