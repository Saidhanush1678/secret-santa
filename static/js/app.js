(function () {
  var csrfMeta = document.querySelector('meta[name="csrf"]');
  var csrf = csrfMeta ? csrfMeta.content : '';

  /* ---------- countdown ---------- */
  document.querySelectorAll('[data-countdown]').forEach(function (el) {
    var target = new Date(el.getAttribute('data-countdown') + 'T00:00:00').getTime();
    var map = { d: el.querySelector('[data-d]'), h: el.querySelector('[data-h]'),
                m: el.querySelector('[data-m]'), s: el.querySelector('[data-s]') };
    function tick() {
      var diff = target - Date.now();
      if (diff <= 0) {
        var last = +sessionStorage.getItem('santa-reload') || 0;
        if (Date.now() - last > 60000) { sessionStorage.setItem('santa-reload', Date.now()); location.reload(); return; }
        diff = 0;
      }
      var s = Math.floor(diff / 1000);
      map.d.textContent = Math.floor(s / 86400);
      map.h.textContent = Math.floor(s % 86400 / 3600);
      map.m.textContent = Math.floor(s % 3600 / 60);
      map.s.textContent = s % 60;
    }
    tick(); setInterval(tick, 1000);
  });

  /* ---------- tilt on the locked card ---------- */
  document.querySelectorAll('[data-tilt]').forEach(function (el) {
    el.addEventListener('pointermove', function (e) {
      var r = el.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      el.style.transform = 'rotateY(' + (x * 14) + 'deg) rotateX(' + (-y * 14) + 'deg)';
    });
    el.addEventListener('pointerleave', function () { el.style.transform = ''; });
  });

  /* ---------- scratch card ---------- */
  var cardEl = document.getElementById('card');
  var canvas = document.getElementById('scratch');
  if (!cardEl || !canvas) return;

  var hint = document.getElementById('hint');
  var instant = document.getElementById('instant');
  var ctx = canvas.getContext('2d', { willReadFrequently: true });
  var revealed = false, dpr = Math.min(window.devicePixelRatio || 1, 2), w = 0, h = 0;

  function paintCoating() {
    w = cardEl.clientWidth; h = cardEl.clientHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.globalCompositeOperation = 'source-over';
    var g = ctx.createLinearGradient(0, 0, w, h);
    g.addColorStop(0, '#c4cacd'); g.addColorStop(0.3, '#f2f4f5'); g.addColorStop(0.55, '#aab2b6');
    g.addColorStop(0.8, '#eceff0'); g.addColorStop(1, '#b6bdc1');
    ctx.fillStyle = g; ctx.fillRect(0, 0, w, h);
    for (var i = 0; i < 1100; i++) {
      var v = Math.random() < 0.5 ? 255 : 90;
      ctx.fillStyle = 'rgba(' + v + ',' + v + ',' + v + ',0.10)';
      ctx.fillRect(Math.random() * w, Math.random() * h, 2, 2);
    }
    ctx.fillStyle = 'rgba(56,68,73,0.78)';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.font = '800 ' + Math.round(w * 0.075) + 'px "Bricolage Grotesque", system-ui, sans-serif';
    ctx.fillText('Scratch to reveal', w / 2, h / 2 - h * 0.04);
    ctx.font = '500 ' + Math.round(w * 0.04) + 'px "Figtree", system-ui, sans-serif';
    ctx.fillText('your Secret Santa match', w / 2, h / 2 + h * 0.1);
    ctx.font = Math.round(w * 0.07) + 'px system-ui, sans-serif';
    ctx.fillText('\u2744', w * 0.09, h * 0.14); ctx.fillText('\u2744', w * 0.91, h * 0.86);
    ctx.globalCompositeOperation = 'destination-out';
    ctx.lineWidth = Math.max(32, w * 0.075); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  }

  function clearedShare() {
    var step = Math.max(6, Math.round(8 * dpr)), cw = canvas.width, ch = canvas.height;
    var data = ctx.getImageData(0, 0, cw, ch).data, clear = 0, total = 0;
    for (var y = 0; y < ch; y += step) {
      for (var x = 0; x < cw; x += step) { total++; if (data[(y * cw + x) * 4 + 3] < 25) clear++; }
    }
    return clear / total;
  }

  function finish(save) {
    if (revealed) return;
    revealed = true;
    canvas.classList.add('done');
    if (instant) instant.style.display = 'none';
    if (hint) hint.textContent = "That's your match. Keep it secret and start shopping!";
    window.dispatchEvent(new CustomEvent('santa:reveal'));
    if (save) {
      fetch('/api/card/revealed', { method: 'POST', headers: { 'X-CSRF-Token': csrf } }).catch(function () {});
    }
  }

  function bindScratching() {
    var drawing = false, last = null, moves = 0;
    function pos(e) {
      var r = canvas.getBoundingClientRect();
      return { x: (e.clientX - r.left) * (w / r.width), y: (e.clientY - r.top) * (h / r.height) };
    }
    function dot(p) { ctx.beginPath(); ctx.arc(p.x, p.y, ctx.lineWidth / 2, 0, Math.PI * 2); ctx.fill(); }
    canvas.addEventListener('pointerdown', function (e) {
      drawing = true; canvas.setPointerCapture(e.pointerId); last = pos(e); dot(last);
    });
    canvas.addEventListener('pointermove', function (e) {
      if (!drawing) return;
      var p = pos(e);
      ctx.beginPath(); ctx.moveTo(last.x, last.y); ctx.lineTo(p.x, p.y); ctx.stroke();
      last = p;
      if (++moves % 6 === 0 && clearedShare() > 0.5) finish(true);
    });
    function up() { if (!drawing) return; drawing = false; if (clearedShare() > 0.5) finish(true); }
    canvas.addEventListener('pointerup', up);
    canvas.addEventListener('pointercancel', up);
  }

  function fill(d) {
    document.getElementById('rName').textContent = d.name;
    document.getElementById('rDept').textContent = d.department || '';
    document.getElementById('rGift').textContent = d.gift;
    document.getElementById('rBudget').textContent = 'Budget: ' + d.budget;
  }

  // The match is only fetched from the server once the draw is final and the date has arrived.
  fetch('/api/card', { headers: { Accept: 'application/json' } })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d.status !== 'ready') { location.reload(); return; }
      fill(d);
      if (d.revealed) {
        canvas.classList.add('done'); revealed = true;
        if (instant) instant.style.display = 'none';
        if (hint) hint.textContent = 'Your match. Keep it secret and start shopping!';
        return;
      }
      var ready = document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve();
      ready.then(function () { paintCoating(); bindScratching(); });
      if (instant) instant.addEventListener('click', function () { finish(true); });
    })
    .catch(function () { if (hint) hint.textContent = 'Could not load your card. Refresh to try again.'; });
})();
