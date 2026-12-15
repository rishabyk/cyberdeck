(function () {
  if (!['localhost', '127.0.0.1'].includes(location.hostname)) return;
  const toC = location.port === '8000';
  const name = toC ? 'CYBERDECK' : 'ARBITRATOR';
  const url = toC ? 'http://localhost:8001' : 'http://localhost:8000';
  const HOLD_MS = 1000;
  const MOVE_LIMIT_PX = 65;

  document.addEventListener('dragstart', (e) => e.preventDefault(), true);
  document.addEventListener('contextmenu', (e) => e.preventDefault(), true);

  function init() {
    const sel = '.hud-brand,.brand,.logo,.topbar h1,header h1,header h2,header h3,header>div:first-child,h1,h2,h3';
    const el = document.querySelector(sel);
    if (!el) return;

    const s = document.createElement('style');
    s.textContent =
      '.kh,.kh *{user-select:none!important;-webkit-user-select:none!important;-webkit-user-drag:none!important;touch-action:none!important;}' +
      '#khb{position:fixed;top:0;left:0;height:6px;width:0;background:#b39ddb;z-index:99998;pointer-events:none;}' +
      '#khm{position:fixed;inset:0;background:rgba(9,11,16,.88);display:none;align-items:center;justify-content:center;z-index:99999;font-family:system-ui,-apple-system,sans-serif;}' +
      '#khm.on{display:flex;}' +
      '.khc{background:#151922;border:1px solid #b39ddb;border-radius:10px;padding:22px;width:310px;text-align:center;color:#eceff4;}' +
      '.kha{display:flex;gap:10px;margin-top:16px;}' +
      '.khk{flex:1;padding:12px;font:600 12px system-ui,sans-serif;border-radius:8px;cursor:pointer;background:#1e2433;border:1px solid #b39ddb;color:#e1bee7;}';
    document.head.appendChild(s);

    const bar = document.createElement('div');
    bar.id = 'khb';
    document.body.appendChild(bar);

    const bg = document.createElement('div');
    bg.id = 'khm';
    bg.innerHTML =
      '<div class="khc"><div style="color:#ce93d8;font-weight:700;font-size:13px;margin-bottom:6px">Switch App</div>' +
      '<p style="color:#9aa5b4;font-size:12px;margin:0">Open ' + name + ' on this screen?</p>' +
      '<div class="kha"><button class="khk" id="kh0" style="border-color:#2d3548;color:#9aa5b4">Cancel</button>' +
      '<button class="khk" id="kh1">Switch</button></div></div>';
    document.body.appendChild(bg);

    document.getElementById('kh0').onclick = () => bg.classList.remove('on');
    document.getElementById('kh1').onclick = () => { location.href = url; };

    el.classList.add('kh');
    el.draggable = false;

    let t = null, sx = 0, sy = 0;
    const stop = () => {
      if (t) { clearTimeout(t); t = null; }
      bar.style.transition = 'none';
      bar.style.width = '0%';
    };
    const go = (x, y) => {
      stop(); sx = x; sy = y;
      bar.style.transition = 'width ' + HOLD_MS + 'ms linear';
      void bar.offsetWidth;
      bar.style.width = '100%';
      t = setTimeout(() => { stop(); bg.classList.add('on'); }, HOLD_MS);
    };

    el.addEventListener('touchstart', (e) => {
      if (e.touches.length !== 1) return stop();
      e.preventDefault();
      go(e.touches[0].clientX, e.touches[0].clientY);
    }, { passive: false, capture: true });

    el.addEventListener('touchmove', (e) => {
      if (!t || e.touches.length !== 1) return;
      const touch = e.touches[0];
      if (Math.hypot(touch.clientX - sx, touch.clientY - sy) > MOVE_LIMIT_PX) stop();
    }, { passive: true });

    el.addEventListener('touchend', stop);
    el.addEventListener('touchcancel', stop);
    el.addEventListener('mousedown', (e) => {
      if (e.button === 0) { e.preventDefault(); go(e.clientX, e.clientY); }
    }, true);
    el.addEventListener('mouseup', stop);
    el.addEventListener('mouseleave', stop);
  }

  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', init) : init();
})();
