/* 3D background: floating gift boxes, falling snow, and a lid-pop + confetti burst
   when a scratch card is revealed (event: "santa:reveal"). Requires Three.js r128. */
(function () {
  var canvas = document.getElementById('scene');
  if (!canvas || !window.THREE) return;
  var renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true });
  } catch (e) { canvas.style.display = 'none'; return; }

  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var speed = reduce ? 0 : 1;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

  var scene = new THREE.Scene();
  var camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
  camera.position.set(0, 0, 9);

  scene.add(new THREE.AmbientLight(0xffffff, 0.75));
  var key = new THREE.DirectionalLight(0xffffff, 0.9); key.position.set(4, 6, 6); scene.add(key);
  var warm = new THREE.PointLight(0xf0b94a, 1.0, 40); warm.position.set(-6, 2, 5); scene.add(warm);

  // soft round sprite for snow and confetti
  var dotTex = (function () {
    var c = document.createElement('canvas'); c.width = c.height = 64;
    var x = c.getContext('2d');
    var g = x.createRadialGradient(32, 32, 2, 32, 32, 30);
    g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    x.fillStyle = g; x.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  })();

  function makeGift(s, boxHex, ribHex) {
    var group = new THREE.Group();
    var boxMat = new THREE.MeshStandardMaterial({ color: boxHex, roughness: 0.4, metalness: 0.1 });
    var ribMat = new THREE.MeshStandardMaterial({ color: ribHex, roughness: 0.25, metalness: 0.5 });
    var body = new THREE.Mesh(new THREE.BoxGeometry(s, s * 0.8, s), boxMat);
    var r1 = new THREE.Mesh(new THREE.BoxGeometry(s * 0.16, s * 0.8 + 0.01, s + 0.01), ribMat);
    var r2 = new THREE.Mesh(new THREE.BoxGeometry(s + 0.01, s * 0.8 + 0.01, s * 0.16), ribMat);
    group.add(body, r1, r2);
    var lid = new THREE.Group();
    lid.position.y = s * 0.5;
    lid.add(
      new THREE.Mesh(new THREE.BoxGeometry(s * 1.1, s * 0.2, s * 1.1), boxMat),
      new THREE.Mesh(new THREE.BoxGeometry(s * 0.16, s * 0.2 + 0.01, s * 1.1 + 0.01), ribMat),
      new THREE.Mesh(new THREE.BoxGeometry(s * 1.1 + 0.01, s * 0.2 + 0.01, s * 0.16), ribMat)
    );
    var bowGeo = new THREE.TorusGeometry(s * 0.14, s * 0.05, 10, 24);
    var b1 = new THREE.Mesh(bowGeo, ribMat); b1.position.set(-s * 0.12, s * 0.2, 0); b1.rotation.y = 0.9;
    var b2 = new THREE.Mesh(bowGeo, ribMat); b2.position.set(s * 0.12, s * 0.2, 0); b2.rotation.y = -0.9;
    lid.add(b1, b2);
    group.add(lid);
    return { group: group, lid: lid, size: s };
  }

  var hero = makeGift(2.2, 0xc8243f, 0xf0b94a);
  hero.group.rotation.set(0.25, 0.5, 0);
  scene.add(hero.group);
  var heroBase = new THREE.Vector3(), heroScale = 1;

  var palette = [[0x1f7a63, 0xf7f4ee], [0xf0b94a, 0xc8243f], [0xf7f4ee, 0xc8243f], [0x2b6fb3, 0xf0b94a], [0xc8243f, 0xf7f4ee]];
  var floaters = [];
  for (var i = 0; i < 9; i++) {
    var p = palette[i % palette.length];
    var f = makeGift(0.45 + Math.random() * 0.55, p[0], p[1]);
    f.group.position.set((Math.random() - 0.5) * 22, (Math.random() - 0.5) * 11, -4 - Math.random() * 8);
    f.group.rotation.set(Math.random() * 3, Math.random() * 3, 0);
    f.spin = 0.2 + Math.random() * 0.4; f.phase = Math.random() * 6; f.baseY = f.group.position.y;
    scene.add(f.group); floaters.push(f);
  }

  // snow
  var SN = 650, snowPos = new Float32Array(SN * 3), snowVel = new Float32Array(SN);
  for (var j = 0; j < SN; j++) {
    snowPos[j * 3] = (Math.random() - 0.5) * 26;
    snowPos[j * 3 + 1] = (Math.random() - 0.5) * 15;
    snowPos[j * 3 + 2] = -10 + Math.random() * 16;
    snowVel[j] = 0.25 + Math.random() * 0.6;
  }
  var snowGeo = new THREE.BufferGeometry();
  snowGeo.setAttribute('position', new THREE.BufferAttribute(snowPos, 3));
  scene.add(new THREE.Points(snowGeo, new THREE.PointsMaterial({
    map: dotTex, size: 0.14, transparent: true, opacity: 0.85, depthWrite: false, color: 0xffffff
  })));

  // reveal effects
  var bursts = [], lidT = -1;
  var confettiColors = [0xf0b94a, 0xc8243f, 0xf7f4ee, 0x3fbf9d, 0x6aa8ff];
  function burst(ox, oy, oz) {
    var n = 170, pos = new Float32Array(n * 3), col = new Float32Array(n * 3), vel = [];
    var c = new THREE.Color();
    for (var k = 0; k < n; k++) {
      pos[k * 3] = ox; pos[k * 3 + 1] = oy; pos[k * 3 + 2] = oz;
      c.setHex(confettiColors[k % confettiColors.length]);
      col[k * 3] = c.r; col[k * 3 + 1] = c.g; col[k * 3 + 2] = c.b;
      vel.push(new THREE.Vector3((Math.random() - 0.5) * 9, 2 + Math.random() * 7, (Math.random() - 0.3) * 6));
    }
    var geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
    var mat = new THREE.PointsMaterial({ map: dotTex, size: 0.28, vertexColors: true, transparent: true, depthWrite: false });
    var pts = new THREE.Points(geo, mat);
    scene.add(pts);
    bursts.push({ pts: pts, vel: vel, life: 0 });
  }
  window.addEventListener('santa:reveal', function () {
    if (reduce) return;
    lidT = 0;
    burst(0, -0.5, 3);
    burst(heroBase.x, heroBase.y + 1, heroBase.z + 1);
  });

  function layout() {
    var w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h; camera.updateProjectionMatrix();
    var hh = Math.tan(22.5 * Math.PI / 180) * camera.position.z, hw = hh * camera.aspect;
    var mode = document.body.getAttribute('data-scene') || 'hero';
    if (w < 760) { heroBase.set(0, hh * 0.7, -2); heroScale = 0.5; }
    else if (mode === 'dash') { heroBase.set(hw * 0.85, -hh * 0.3, -1); heroScale = 0.75; }
    else { heroBase.set(hw * 0.5, 0, 0); heroScale = 1; }
    hero.group.scale.setScalar(heroScale);
  }
  window.addEventListener('resize', layout);
  layout();

  var px = 0, py = 0;
  window.addEventListener('pointermove', function (e) {
    px = e.clientX / window.innerWidth - 0.5;
    py = e.clientY / window.innerHeight - 0.5;
  });

  var last = performance.now(), t = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    var dt = Math.min((now - last) / 1000, 0.05); last = now; t += dt;

    hero.group.position.set(heroBase.x, heroBase.y + Math.sin(t * 1.2) * 0.15 * speed, heroBase.z);
    hero.group.rotation.y = 0.5 + t * 0.35 * speed + px * 0.6;
    hero.group.rotation.x = 0.25 + py * 0.3;

    floaters.forEach(function (f) {
      f.group.rotation.y += f.spin * dt * speed;
      f.group.position.y = f.baseY + Math.sin(t * 0.8 + f.phase) * 0.35 * speed;
    });

    var a = snowGeo.attributes.position.array;
    for (var s = 0; s < SN; s++) {
      a[s * 3 + 1] -= snowVel[s] * dt * speed;
      a[s * 3] += Math.sin(t + s) * 0.002 * speed;
      if (a[s * 3 + 1] < -7.5) a[s * 3 + 1] = 7.5;
    }
    snowGeo.attributes.position.needsUpdate = true;

    // lid pops off, hangs for a beat, then settles back
    if (lidT >= 0) {
      lidT += dt;
      var up = Math.min(lidT / 0.9, 1), back = Math.max((lidT - 1.6) / 1.0, 0);
      var k = (1 - Math.pow(1 - up, 3)) * (1 - Math.min(back, 1));
      hero.lid.position.y = hero.size * 0.5 + k * 2.4;
      hero.lid.rotation.z = k * 0.8; hero.lid.rotation.x = k * 0.35;
      if (lidT > 2.7) { lidT = -1; hero.lid.position.y = hero.size * 0.5; hero.lid.rotation.set(0, 0, 0); }
    }

    for (var b = bursts.length - 1; b >= 0; b--) {
      var bu = bursts[b], arr = bu.pts.geometry.attributes.position.array;
      bu.life += dt;
      for (var q = 0; q < bu.vel.length; q++) {
        bu.vel[q].y -= 9 * dt;
        arr[q * 3] += bu.vel[q].x * dt; arr[q * 3 + 1] += bu.vel[q].y * dt; arr[q * 3 + 2] += bu.vel[q].z * dt;
      }
      bu.pts.geometry.attributes.position.needsUpdate = true;
      bu.pts.material.opacity = Math.max(0, 1 - bu.life / 2.8);
      if (bu.life > 2.8) { scene.remove(bu.pts); bu.pts.geometry.dispose(); bu.pts.material.dispose(); bursts.splice(b, 1); }
    }

    camera.position.x += (px * 0.8 * speed - camera.position.x) * 0.05;
    camera.position.y += (-py * 0.5 * speed - camera.position.y) * 0.05;
    camera.lookAt(0, 0, 0);
    renderer.render(scene, camera);
  }
  requestAnimationFrame(frame);
})();
