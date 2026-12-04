"""
ih_motion.py : แอนิเมชันสไตล์ Framer Motion สำหรับแอป Inventory Health (modules/ih_app.py)

ทำงานฝั่งเบราว์เซอร์ล้วน (CSS + MutationObserver) ไม่ต้องต่อเน็ต ไม่มีไลบรารีภายนอก:
1. การ์ดและส่วนเนื้อหาค่อยๆ ลอยขึ้น + คมชัดแบบไล่จังหวะ (Staggered Blur Fade-Up) ทุกครั้งที่เปลี่ยนหน้าหรือกรอง
2. ตัวเลขบนการ์ด KPI และการ์ด 5 กลุ่มวิ่งนับขึ้นนุ่มๆ จาก 0 ถึงค่าจริง (Smooth Count-Up)
3. เส้นกราฟ (Sparkline / Line chart) วาดลากเส้นจากซ้ายไปขวา + แท่งกราฟค่อยๆ ยืดขึ้นจากฐาน
4. แถบสัดส่วน (Stacked bar / Incoming bar) ยืดขยายจากซ้ายไปขวา
5. การ์ดทุกใบลอยขึ้นนุ่มๆ 5px พร้อมแสงกระจกตามตำแหน่งเมาส์ (whileHover y:-5 + Glass Spotlight)
6. ป๊อปอัป / โมดอลเด้งขยายแบบสปริงนุ่มๆ และเมนูซ้ายขยับรับเมาส์ลื่นตา
"""

MOTION_CSS = r"""
/* ---------- Framer-Motion-Style Animations (ih_motion.py) ---------- */
@keyframes ihFadeUp{
  0%{opacity:0;transform:translateY(14px) scale(.988);filter:blur(3px)}
  100%{opacity:1;transform:translateY(0) scale(1);filter:blur(0)}
}
@keyframes ihBarGrowY{
  0%{transform:scaleY(0);opacity:.25}
  100%{transform:scaleY(1);opacity:1}
}
@keyframes ihBarGrowX{
  0%{transform:scaleX(0);opacity:.4}
  100%{transform:scaleX(1);opacity:1}
}
@keyframes ihModalIn{
  0%{opacity:0;transform:translateY(10px) scale(.965)}
  100%{opacity:1;transform:translateY(0) scale(1)}
}
@keyframes ihBackdropIn{
  0%{opacity:0}
  100%{opacity:1}
}

.ih-shell .ih-enter{
  animation:ihFadeUp .52s cubic-bezier(.22,1,.36,1) both;
  animation-delay:var(--ih-d,0ms);
}
.ih-shell .ic-bar-grow{
  transform-box:fill-box;
  transform-origin:bottom center;
  animation:ihBarGrowY .58s cubic-bezier(.22,1,.36,1) both;
  animation-delay:var(--ih-d,0ms);
}
.ih-shell .ic-stack i,.ih-shell .ic-inc i{
  transform-origin:left center;
  animation:ihBarGrowX .62s cubic-bezier(.22,1,.36,1) both;
}

/* Hover lift แบบ Framer Motion (whileHover y:-5) + แสงกระจกตามเมาส์ */
.ih-shell .ih-card,.ih-shell .ic-gcard{
  position:relative;
  transition:transform .28s cubic-bezier(.22,1,.36,1),box-shadow .28s cubic-bezier(.22,1,.36,1),border-color .28s ease !important;
}
.ih-shell .ih-card::after,.ih-shell .ic-gcard::after{
  content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;opacity:0;
  transition:opacity .28s ease;
  background:radial-gradient(280px circle at var(--mx,50%) var(--my,50%),rgba(255,255,255,.32),transparent 70%);
}
.ih-shell.theme-dark .ih-card::after,.ih-shell.theme-dark .ic-gcard::after{
  background:radial-gradient(280px circle at var(--mx,50%) var(--my,50%),rgba(255,255,255,.08),transparent 70%);
}
.ih-shell .ih-card:hover::after,.ih-shell .ic-gcard:hover::after{opacity:1}
.ih-shell .ih-card:hover,.ih-shell .ic-gcard:hover{transform:translateY(-5px) !important}
.ih-shell .ic-gcard:active{transform:translateY(-2px) scale(.988) !important}
.ih-shell .ih-pop .ih-card:hover,.ih-shell .ic-max:hover,.ih-shell .ic-mbox .ih-card:hover{transform:none !important}
.ih-shell .ih-pop .ih-card:hover::after,.ih-shell .ic-max:hover::after{opacity:0}

/* แถบเมนูซ้าย + ปุ่มตัวกรอง ขยับนุ่มรับเมาส์ */
.ih-shell .ih-navb.jupyter-button{
  transition:background .18s ease,transform .22s cubic-bezier(.22,1,.36,1),color .18s ease !important;
}
.ih-shell:not(.ih-navmin):not(.code-on) .ih-navb.jupyter-button:hover{transform:translateX(3px)}
.ih-shell .ih-fpills .jupyter-button,.ih-shell .ic-seg .jupyter-button,.ih-shell .ic-seg1,.ih-shell .ic-chipf{
  transition:background .2s ease,color .2s ease,transform .18s cubic-bezier(.22,1,.36,1),box-shadow .2s ease !important;
}
.ih-shell .ih-fpills .jupyter-button:active,.ih-shell .ic-seg1:active,.ih-shell .ic-tbtn:active,.ih-shell .ic-ibtn:active{
  transform:scale(.96) !important;
}
.ih-shell .ic-bd{
  transition:transform .22s cubic-bezier(.22,1,.36,1),box-shadow .22s ease !important;
}
.ih-shell .ic-bd:hover{transform:translateX(3px)}

/* ป๊อปอัป / โมดอลเด้งเข้าแบบสปริง */
.ih-shell .ic-modal{animation:ihBackdropIn .2s ease both}
.ih-shell .ic-mbox,.ih-shell .ih-pop .ih-card{animation:ihModalIn .32s cubic-bezier(.22,1,.36,1) both}

/* ตาราง: แถวไฮไลต์นุ่มๆ */
.ih-shell .ih-table tbody tr td{transition:background .16s ease}

@media (prefers-reduced-motion:reduce){
  .ih-shell .ih-enter,.ih-shell .ic-bar-grow,.ih-shell .ic-stack i,.ih-shell .ic-inc i,
  .ih-shell .ic-modal,.ih-shell .ic-mbox,.ih-shell .ih-pop .ih-card{animation:none !important}
  .ih-shell .ih-card::after,.ih-shell .ic-gcard::after{display:none !important}
  .ih-shell .ih-card:hover,.ih-shell .ic-gcard:hover,.ih-shell .ih-navb.jupyter-button:hover,.ih-shell .ic-bd:hover{transform:none !important}
}
"""

MOTION_JS = r"""
if (!window.__ihMotionV1) {
  window.__ihMotionV1 = (function () {
    var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var seen = new WeakSet();

    function fmtNum(val, dec, hasComma) {
      var s = dec > 0 ? val.toFixed(dec) : String(Math.round(val));
      if (!hasComma) return s;
      var p = s.split('.');
      p[0] = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
      return p.join('.');
    }

    function countUp(el) {
      if (reduced || seen.has(el)) return;
      seen.add(el);
      var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), tn = null, n;
      while ((n = w.nextNode())) {
        if (/\d/.test(n.nodeValue)) { tn = n; break; }
      }
      if (!tn) return;
      var raw = tn.nodeValue;
      var m = raw.match(/^([^0-9\-]*)(\-?[\d,]+(?:\.\d+)?)(.*)$/);
      if (!m) return;
      var pre = m[1], numStr = m[2], suf = m[3];
      var target = parseFloat(numStr.replace(/,/g, ''));
      if (!isFinite(target) || target === 0) return;
      var dec = numStr.indexOf('.') >= 0 ? numStr.split('.')[1].length : 0;
      var hasComma = numStr.indexOf(',') >= 0 || Math.abs(target) >= 1000;
      var t0 = performance.now(), dur = 640;
      function step(now) {
        if (!tn.isConnected) return;
        var p = Math.min(1, (now - t0) / dur);
        var e = 1 - Math.pow(1 - p, 3);
        tn.nodeValue = pre + fmtNum(target * e, dec, hasComma) + suf;
        if (p < 1) requestAnimationFrame(step);
        else tn.nodeValue = raw;
      }
      requestAnimationFrame(step);
    }

    function drawStroke(el, delayMs) {
      if (reduced || seen.has(el) || typeof el.getTotalLength !== 'function') return;
      seen.add(el);
      try {
        var len = el.getTotalLength();
        if (!len || !isFinite(len) || len < 4) return;
        el.style.strokeDasharray = len + ' ' + len;
        el.style.strokeDashoffset = String(len);
        el.style.transition = 'none';
        el.getBoundingClientRect();
        el.style.transition = 'stroke-dashoffset 0.78s cubic-bezier(.22,1,.36,1) ' + (delayMs || 0) + 'ms';
        el.style.strokeDashoffset = '0';
      } catch (e) {}
    }

    function animateRoot(root) {
      if (reduced || !root || !root.querySelectorAll) return;
      // 1) Stagger entrance สำหรับการ์ดและส่วนหลักที่เพิ่งปรากฏ (ล้างคลาสเมื่อจบเพื่อไม่ให้ค้าง stacking context)
      var idx = 0;
      root.querySelectorAll('.ih-kpi,.ih-card,.ic-gcard,.ic-flow,.ic-take').forEach(function (el) {
        if (seen.has(el) || el.closest('.ic-modal,.ih-pop')) return;
        seen.add(el);
        el.style.setProperty('--ih-d', Math.min(idx * 45, 360) + 'ms');
        el.classList.add('ih-enter');
        el.addEventListener('animationend', function onEnd(ev) {
          if (ev.target !== el) return;
          el.classList.remove('ih-enter');
          el.style.removeProperty('--ih-d');
          el.removeEventListener('animationend', onEnd);
        });
        idx++;
      });
      // 2) นับเลข KPI และเลข SKU บนการ์ดกลุ่ม
      root.querySelectorAll('.ih-kpi-value,.ic-gcard .gv').forEach(countUp);
      // 3) เส้นกราฟ Sparkline + Line chart วาดจากซ้ายไปขวา
      var sIdx = 0;
      root.querySelectorAll('svg polyline, svg path[fill="none"]').forEach(function (p) {
        if (p.closest('.ih-wnav,.ih-topw,.ic-tbtn,.ic-ibtn,.ih-ctrl')) return;
        drawStroke(p, Math.min(sIdx * 60, 300));
        sIdx++;
      });
      // 4) แท่งกราฟแท่งค่อยๆ ยืดขึ้นจากฐาน
      root.querySelectorAll('svg').forEach(function (svg) {
        if (svg.closest('.ih-wnav,.ih-topw,.ic-tbtn,.ic-ibtn,.ih-ctrl')) return;
        var rects = svg.querySelectorAll('rect[fill]:not([fill="none"])');
        rects.forEach(function (r, i) {
          if (seen.has(r)) return;
          seen.add(r);
          r.style.setProperty('--ih-d', Math.min(i * 14, 280) + 'ms');
          r.classList.add('ic-bar-grow');
        });
      });
    }

    // แสงกระจกนุ่มๆ ตามเมาส์บนการ์ด (GPU composited via CSS vars)
    document.addEventListener('pointermove', function (ev) {
      if (reduced) return;
      var c = ev.target && ev.target.closest ? ev.target.closest('.ih-shell .ih-card, .ih-shell .ic-gcard') : null;
      if (!c) return;
      var r = c.getBoundingClientRect();
      c.style.setProperty('--mx', (ev.clientX - r.left).toFixed(1) + 'px');
      c.style.setProperty('--my', (ev.clientY - r.top).toFixed(1) + 'px');
    }, { passive: true });

    var watched = new WeakSet();
    function attach(shell) {
      if (!shell || watched.has(shell)) return;
      watched.add(shell);
      animateRoot(shell);
      var timer = null;
      new MutationObserver(function (ms) {
        var added = false;
        for (var i = 0; i < ms.length; i++) if (ms[i].addedNodes && ms[i].addedNodes.length) { added = true; break; }
        if (!added) return;
        clearTimeout(timer);
        timer = setTimeout(function () { animateRoot(shell); }, 16);
      }).observe(shell, { childList: true, subtree: true });
    }

    return { attach: attach, animate: animateRoot };
  })();
}
var s = this.closest('.ih-shell');
if (s && window.__ihMotionV1) window.__ihMotionV1.attach(s);
"""
