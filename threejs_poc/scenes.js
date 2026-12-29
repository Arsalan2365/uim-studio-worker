import * as THREE from "./vendor/three.module.min.js";

/*
 * UniverseInMinute Studio — Phase 3.12.1 Direct Three.js Cinematic Prototype
 * 5 genuinely animated 3D scenes driven strictly by deterministic time tSec.
 * Zero requestAnimationFrame, zero Date.now(), zero external image assets.
 *
 * Phase 3.12.1 visual polish fixes:
 *   1. SPACE: True 3D spherical FBM noise (no vertical stripes / UV seam),
 *      realistic ocean roughness (no plastic glare), pulled-back framing.
 *   2. HISTORY: Soft radial-alpha circular dust sprites + twilight sky horizon dome.
 *   3. MYSTERY: Soft radial-alpha dust sprites + articulated brass banker lamp
 *      with curved glass shade, brass collar, finial, and aligned volumetric beam.
 *   4. ENGINEERING: Pulled-back framing & enlarged steel backplate so brass master,
 *      titanium pinion, and bronze idler gears remain 100% unclipped 0–6s.
 */

// ---------------------------------------------------------------------------
// Deterministic PRNG & 2D/3D Smooth Value Noise
// ---------------------------------------------------------------------------
function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hash2(x, y, seed = 1337) {
  let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(seed, 1442695041);
  h = (h ^ (h >>> 13)) >>> 0;
  h = Math.imul(h, 1274126177) >>> 0;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function smoothNoise(x, y, seed = 1337) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = x - xi;
  const yf = y - yi;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const a = hash2(xi, yi, seed);
  const b = hash2(xi + 1, yi, seed);
  const c = hash2(xi, yi + 1, seed);
  const d = hash2(xi + 1, yi + 1, seed);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}

function fbm(x, y, octaves = 4, seed = 1337) {
  let val = 0;
  let amp = 0.5;
  let freq = 1;
  for (let i = 0; i < octaves; i++) {
    val += amp * smoothNoise(x * freq, y * freq, seed + i * 97);
    freq *= 2.02;
    amp *= 0.5;
  }
  return val;
}

function hash3(x, y, z, seed = 1337) {
  let h =
    Math.imul(x, 374761393) +
    Math.imul(y, 668265263) +
    Math.imul(z, 2147483647) +
    Math.imul(seed, 1442695041);
  h = (h ^ (h >>> 13)) >>> 0;
  h = Math.imul(h, 1274126177) >>> 0;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

function smoothNoise3(x, y, z, seed = 1337) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const zi = Math.floor(z);
  const xf = x - xi;
  const yf = y - yi;
  const zf = z - zi;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const w = zf * zf * (3 - 2 * zf);

  const c000 = hash3(xi, yi, zi, seed);
  const c100 = hash3(xi + 1, yi, zi, seed);
  const c010 = hash3(xi, yi + 1, zi, seed);
  const c110 = hash3(xi + 1, yi + 1, zi, seed);
  const c001 = hash3(xi, yi, zi + 1, seed);
  const c101 = hash3(xi + 1, yi, zi + 1, seed);
  const c011 = hash3(xi, yi + 1, zi + 1, seed);
  const c111 = hash3(xi + 1, yi + 1, zi + 1, seed);

  const x00 = c000 + (c100 - c000) * u;
  const x10 = c010 + (c110 - c010) * u;
  const x01 = c001 + (c101 - c001) * u;
  const x11 = c011 + (c111 - c011) * u;
  const y0 = x00 + (x10 - x00) * v;
  const y1 = x01 + (x11 - x01) * v;
  return y0 + (y1 - y0) * w;
}

function fbm3(x, y, z, octaves = 5, seed = 1337) {
  let val = 0;
  let amp = 0.5;
  let freq = 1;
  let norm = 0;
  for (let i = 0; i < octaves; i++) {
    val += amp * smoothNoise3(x * freq, y * freq, z * freq, seed + i * 131);
    norm += amp;
    freq *= 2.04;
    amp *= 0.5;
  }
  return val / norm;
}

function makeCanvas(w, h) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  return c;
}

function makeTex(canvas, isColor = true, repeatX = 1, repeatY = 1) {
  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  if (isColor) tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

// Radial-alpha soft circular dust sprite (eliminates square pixel particles)
function makeSoftParticleTexture(size = 64) {
  const c = makeCanvas(size, size);
  const ctx = c.getContext("2d");
  const r = size / 2;
  const grad = ctx.createRadialGradient(r, r, 0, r, r, r);
  grad.addColorStop(0.0, "rgba(255, 248, 232, 1.0)");
  grad.addColorStop(0.28, "rgba(255, 232, 195, 0.72)");
  grad.addColorStop(0.62, "rgba(255, 212, 155, 0.22)");
  grad.addColorStop(1.0, "rgba(255, 200, 140, 0.0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

// ---------------------------------------------------------------------------
// Procedural PBR Texture Generators (Albedo + Bump + Roughness)
// ---------------------------------------------------------------------------
function makeStoneTextures(seed = 11, size = 256) {
  const col = makeCanvas(size, size);
  const bmp = makeCanvas(size, size);
  const rgh = makeCanvas(size, size);
  const cc = col.getContext("2d");
  const bc = bmp.getContext("2d");
  const rc = rgh.getContext("2d");
  const ci = cc.createImageData(size, size);
  const bi = bc.createImageData(size, size);
  const ri = rc.createImageData(size, size);

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const idx = (y * size + x) * 4;
      const n = fbm(x / 32, y / 32, 4, seed);
      const veins = Math.sin(y / 18 + n * 4.5) * 0.5 + 0.5;
      const crack = Math.abs(fbm(x / 20, y / 20, 3, seed + 55) - 0.5) < 0.015 ? -0.35 : 0;
      const v = Math.max(0, Math.min(1, 0.52 + 0.24 * n + 0.14 * veins + crack));
      ci.data[idx] = Math.round(158 + 72 * v);
      ci.data[idx + 1] = Math.round(138 + 64 * v);
      ci.data[idx + 2] = Math.round(108 + 52 * v);
      ci.data[idx + 3] = 255;
      const bv = Math.round(v * 255);
      bi.data[idx] = bi.data[idx + 1] = bi.data[idx + 2] = bv;
      bi.data[idx + 3] = 255;
      const rv = Math.round((0.74 + (1 - v) * 0.22) * 255);
      ri.data[idx] = ri.data[idx + 1] = ri.data[idx + 2] = rv;
      ri.data[idx + 3] = 255;
    }
  }
  cc.putImageData(ci, 0, 0);
  bc.putImageData(bi, 0, 0);
  rc.putImageData(ri, 0, 0);
  return {
    map: makeTex(col, true, 2, 2),
    bumpMap: makeTex(bmp, false, 2, 2),
    roughnessMap: makeTex(rgh, false, 2, 2),
  };
}

function makeBrushedMetalTextures(baseRGB, seed = 21, size = 256) {
  const col = makeCanvas(size, size);
  const rgh = makeCanvas(size, size);
  const bmp = makeCanvas(size, size);
  const cc = col.getContext("2d");
  const rc = rgh.getContext("2d");
  const bc = bmp.getContext("2d");
  const ci = cc.createImageData(size, size);
  const ri = rc.createImageData(size, size);
  const bi = bc.createImageData(size, size);

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const idx = (y * size + x) * 4;
      const streak = fbm(x / 64, y / 2.2, 3, seed);
      const grain = fbm(x / 18, y / 18, 2, seed + 17);
      const factor = 0.84 + 0.24 * streak + 0.08 * grain;
      ci.data[idx] = Math.min(255, Math.round(baseRGB[0] * factor));
      ci.data[idx + 1] = Math.min(255, Math.round(baseRGB[1] * factor));
      ci.data[idx + 2] = Math.min(255, Math.round(baseRGB[2] * factor));
      ci.data[idx + 3] = 255;
      const rv = Math.round((0.19 + 0.22 * (1 - streak)) * 255);
      ri.data[idx] = ri.data[idx + 1] = ri.data[idx + 2] = rv;
      ri.data[idx + 3] = 255;
      const bv = Math.round((0.35 + 0.55 * streak) * 255);
      bi.data[idx] = bi.data[idx + 1] = bi.data[idx + 2] = bv;
      bi.data[idx + 3] = 255;
    }
  }
  cc.putImageData(ci, 0, 0);
  rc.putImageData(ri, 0, 0);
  bc.putImageData(bi, 0, 0);
  return {
    map: makeTex(col, true, 1, 1),
    roughnessMap: makeTex(rgh, false, 1, 1),
    bumpMap: makeTex(bmp, false, 1, 1),
  };
}

function makeWoodTextures(seed = 42, size = 256) {
  const col = makeCanvas(size, size);
  const bmp = makeCanvas(size, size);
  const rgh = makeCanvas(size, size);
  const cc = col.getContext("2d");
  const bc = bmp.getContext("2d");
  const rc = rgh.getContext("2d");
  const ci = cc.createImageData(size, size);
  const bi = bc.createImageData(size, size);
  const ri = rc.createImageData(size, size);

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const idx = (y * size + x) * 4;
      const n = fbm(x / 60, y / 10, 4, seed);
      const ring = Math.sin(y / 6.5 + n * 7.0) * 0.5 + 0.5;
      const v = 0.25 + 0.55 * ring + 0.2 * n;
      ci.data[idx] = Math.round(52 + 48 * v);
      ci.data[idx + 1] = Math.round(31 + 28 * v);
      ci.data[idx + 2] = Math.round(19 + 15 * v);
      ci.data[idx + 3] = 255;
      const bv = Math.round(v * 255);
      bi.data[idx] = bi.data[idx + 1] = bi.data[idx + 2] = bv;
      bi.data[idx + 3] = 255;
      const rv = Math.round((0.38 + (1 - v) * 0.35) * 255);
      ri.data[idx] = ri.data[idx + 1] = ri.data[idx + 2] = rv;
      ri.data[idx + 3] = 255;
    }
  }
  cc.putImageData(ci, 0, 0);
  bc.putImageData(bi, 0, 0);
  rc.putImageData(ri, 0, 0);
  return {
    map: makeTex(col, true, 2, 2),
    bumpMap: makeTex(bmp, false, 2, 2),
    roughnessMap: makeTex(rgh, false, 2, 2),
  };
}

// Seamless true 3D spherical planet generator (eliminates stripes & UV seams)
function makePlanetTextures(w = 512, h = 256) {
  const col = makeCanvas(w, h);
  const bmp = makeCanvas(w, h);
  const rgh = makeCanvas(w, h);
  const cld = makeCanvas(w, h);
  const cc = col.getContext("2d");
  const bc = bmp.getContext("2d");
  const rc = rgh.getContext("2d");
  const dc = cld.getContext("2d");
  const ci = cc.createImageData(w, h);
  const bi = bc.createImageData(w, h);
  const ri = rc.createImageData(w, h);
  const di = dc.createImageData(w, h);

  const clamp01 = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);
  const lerp = (a, b, t) => a + (b - a) * t;

  for (let y = 0; y < h; y++) {
    const lat = (y / h - 0.5) * Math.PI;
    const cosLat = Math.cos(lat);
    const sinLat = Math.sin(lat);
    const absLat = Math.abs(sinLat);

    for (let x = 0; x < w; x++) {
      const idx = (y * w + x) * 4;
      const lon = (x / w) * Math.PI * 2;
      // Exact 3D unit sphere vector -> zero seams, zero vertical striping
      const sx = cosLat * Math.cos(lon);
      const sy = sinLat;
      const sz = cosLat * Math.sin(lon);

      const warp = (fbm3(sx * 1.9 + 1.1, sy * 1.9, sz * 1.9 + 2.3, 3, 51) - 0.5) * 0.48;
      const elev = fbm3(sx * 2.15 + warp, sy * 2.15 - warp * 0.6, sz * 2.15 + warp, 5, 101);
      const ridge = 1.0 - Math.abs(fbm3(sx * 4.5, sy * 4.5, sz * 4.5, 4, 151) * 2.0 - 1.0);
      const moisture = fbm3(sx * 2.6 + 5.2, sy * 2.8 - 1.7, sz * 2.6 + 3.4, 4, 202);
      const cloud = fbm3(sx * 3.1 - 2.2, sy * 4.4 + 0.9, sz * 3.1 + 1.5, 4, 303);

      // Natural subtropical aridity band (~20-32 deg latitude) modulated by 3D noise
      const subtropicalArid = Math.exp(-Math.pow((absLat - 0.36) / 0.19, 2));
      const aridity = clamp01(subtropicalArid * 0.65 + (0.6 - moisture) * 0.85);

      let r, g, b, rough, bump;
      const iceThreshold = 0.85 + (elev - 0.5) * 0.12 - (moisture - 0.5) * 0.08;

      if (absLat > iceThreshold) {
        // Polar ice cap
        const shade = 0.88 + 0.12 * elev;
        r = Math.round(212 * shade);
        g = Math.round(224 * shade);
        b = Math.round(238 * shade);
        rough = 218;
        bump = 150;
      } else if (elev < 0.495) {
        // Ocean: deep abyssal blue -> turquoise coastal shelf
        const t = clamp01(elev / 0.495);
        const shallow = Math.pow(t, 4.0);
        r = Math.round(lerp(8, 28, shallow));
        g = Math.round(lerp(24, 92, shallow));
        b = Math.round(lerp(62, 134, shallow));
        // Higher roughness prevents harsh plastic mirror dot while keeping subtle sheen
        rough = 166;
        bump = 24;
      } else {
        // Continent biome blending
        const hgt = clamp01((elev - 0.495) / 0.505);
        const mountain = clamp01((hgt + ridge * 0.28 - 0.52) * 2.4);

        // Forest green -> olive savanna -> warm ochre desert
        const vegR = lerp(38, 166, aridity);
        const vegG = lerp(74, 140, aridity);
        const vegB = lerp(40, 96, aridity);

        // Micro-variation from 3D moisture & elevation
        const varTone = 0.86 + 0.26 * (moisture - 0.5) + 0.18 * hgt;
        r = vegR * varTone;
        g = vegG * varTone;
        b = vegB * varTone;

        // Subtle alpine rock/snow blend
        r = lerp(r, 152, mountain * 0.72);
        g = lerp(g, 148, mountain * 0.72);
        b = lerp(b, 144, mountain * 0.72);

        if (hgt > 0.78 && absLat > 0.35) {
          const snow = clamp01((hgt - 0.78) * 5.0);
          r = lerp(r, 224, snow);
          g = lerp(g, 230, snow);
          b = lerp(b, 236, snow);
        }

        // Sandy coastal tint
        if (hgt < 0.045) {
          const beach = 1.0 - hgt / 0.045;
          r = lerp(r, 152, beach * 0.55);
          g = lerp(g, 140, beach * 0.55);
          b = lerp(b, 108, beach * 0.55);
        }

        r = Math.max(0, Math.min(255, Math.round(r)));
        g = Math.max(0, Math.min(255, Math.round(g)));
        b = Math.max(0, Math.min(255, Math.round(b)));
        rough = Math.round(lerp(208, 240, mountain));
        bump = Math.round(85 + clamp01(hgt * 0.75 + ridge * 0.35) * 170);
      }

      ci.data[idx] = r;
      ci.data[idx + 1] = g;
      ci.data[idx + 2] = b;
      ci.data[idx + 3] = 255;
      bi.data[idx] = bi.data[idx + 1] = bi.data[idx + 2] = bump;
      bi.data[idx + 3] = 255;
      ri.data[idx] = ri.data[idx + 1] = ri.data[idx + 2] = rough;
      ri.data[idx + 3] = 255;

      const ca = clamp01((cloud - 0.49) * 3.0);
      di.data[idx] = 236;
      di.data[idx + 1] = 242;
      di.data[idx + 2] = 252;
      di.data[idx + 3] = Math.round(ca * 195);
    }
  }
  cc.putImageData(ci, 0, 0);
  bc.putImageData(bi, 0, 0);
  rc.putImageData(ri, 0, 0);
  dc.putImageData(di, 0, 0);
  return {
    map: makeTex(col, true, 1, 1),
    bumpMap: makeTex(bmp, false, 1, 1),
    roughnessMap: makeTex(rgh, false, 1, 1),
    cloudMap: makeTex(cld, true, 1, 1),
  };
}

// ---------------------------------------------------------------------------
// Gear Geometry Helper (Exact Pitch Circle ExtrudeGeometry)
// ---------------------------------------------------------------------------
function createGearGeometry(teeth, moduleSize, thickness, holeRadius, spokeCount = 0) {
  const pitchR = (teeth * moduleSize) / 2;
  const addendum = moduleSize * 0.85;
  const dedendum = moduleSize * 1.1;
  const outerR = pitchR + addendum;
  const rootR = Math.max(holeRadius + moduleSize * 0.7, pitchR - dedendum);

  const shape = new THREE.Shape();
  const step = (Math.PI * 2) / teeth;

  for (let i = 0; i < teeth; i++) {
    const a0 = i * step;
    const a1 = a0 + step * 0.18;
    const a2 = a0 + step * 0.30;
    const a3 = a0 + step * 0.56;
    const a4 = a0 + step * 0.68;

    const p0x = Math.cos(a0) * rootR;
    const p0y = Math.sin(a0) * rootR;
    if (i === 0) shape.moveTo(p0x, p0y);
    else shape.lineTo(p0x, p0y);

    shape.lineTo(Math.cos(a1) * rootR, Math.sin(a1) * rootR);
    shape.lineTo(Math.cos(a2) * outerR, Math.sin(a2) * outerR);
    shape.lineTo(Math.cos(a3) * outerR, Math.sin(a3) * outerR);
    shape.lineTo(Math.cos(a4) * rootR, Math.sin(a4) * rootR);
  }
  shape.closePath();

  const hole = new THREE.Path();
  hole.absarc(0, 0, holeRadius, 0, Math.PI * 2, true);
  shape.holes.push(hole);

  if (spokeCount > 0 && rootR > holeRadius * 2.2) {
    const innerR = holeRadius + (rootR - holeRadius) * 0.25;
    const outerCut = rootR - (rootR - holeRadius) * 0.22;
    const gap = (Math.PI * 2) / spokeCount;
    for (let s = 0; s < spokeCount; s++) {
      const sa = s * gap + gap * 0.18;
      const ea = (s + 1) * gap - gap * 0.18;
      const win = new THREE.Path();
      const segs = 10;
      for (let k = 0; k <= segs; k++) {
        const a = sa + (ea - sa) * (k / segs);
        const px = Math.cos(a) * outerCut;
        const py = Math.sin(a) * outerCut;
        if (k === 0) win.moveTo(px, py);
        else win.lineTo(px, py);
      }
      for (let k = segs; k >= 0; k--) {
        const a = sa + (ea - sa) * (k / segs);
        win.lineTo(Math.cos(a) * innerR, Math.sin(a) * innerR);
      }
      win.closePath();
      shape.holes.push(win);
    }
  }

  const geo = new THREE.ExtrudeGeometry(shape, {
    depth: thickness,
    bevelEnabled: true,
    bevelThickness: thickness * 0.08,
    bevelSize: moduleSize * 0.06,
    bevelSegments: 2,
    curveSegments: 16,
  });
  geo.center();
  return { geometry: geo, pitchRadius: pitchR };
}

// ---------------------------------------------------------------------------
// SCENE 1: HISTORY — Ancient Travertine Colonnade, Horizon Sky & Soft Dust
// ---------------------------------------------------------------------------
function buildHistoryScene(aspect, softDustTex) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1b1510);
  scene.fog = new THREE.FogExp2(0x2d2117, 0.032);

  const camera = new THREE.PerspectiveCamera(42, aspect, 0.1, 140);

  // Atmospheric twilight horizon gradient sky dome behind the rear arch
  const skyDome = new THREE.Mesh(
    new THREE.SphereGeometry(72, 32, 20),
    new THREE.ShaderMaterial({
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
      uniforms: {
        uHorizon: { value: new THREE.Color(0x8e5630) },
        uMid: { value: new THREE.Color(0x2a242c) },
        uZenith: { value: new THREE.Color(0x0d1220) },
        uSunDir: { value: new THREE.Vector3(-0.72, 0.24, -0.65).normalize() },
      },
      vertexShader: `
        varying vec3 vWorldDir;
        void main() {
          vWorldDir = normalize(position);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        uniform vec3 uHorizon;
        uniform vec3 uMid;
        uniform vec3 uZenith;
        uniform vec3 uSunDir;
        varying vec3 vWorldDir;
        void main() {
          float h = clamp(vWorldDir.y, 0.0, 1.0);
          vec3 col = mix(uHorizon, uMid, smoothstep(0.0, 0.24, h));
          col = mix(col, uZenith, smoothstep(0.20, 0.72, h));
          float glow = pow(max(dot(normalize(vWorldDir), uSunDir), 0.0), 8.0);
          col += vec3(0.45, 0.24, 0.08) * glow * smoothstep(0.65, 0.0, h);
          gl_FragColor = vec4(col, 1.0);
        }
      `,
    })
  );
  scene.add(skyDome);

  const stone = makeStoneTextures(11, 256);
  const stoneMat = new THREE.MeshStandardMaterial({
    map: stone.map,
    bumpMap: stone.bumpMap,
    bumpScale: 0.08,
    roughnessMap: stone.roughnessMap,
    roughness: 0.92,
    metalness: 0.04,
  });
  const darkStoneMat = stoneMat.clone();
  darkStoneMat.color = new THREE.Color(0x9a8976);

  // Flagstone floor
  const floor = new THREE.Mesh(new THREE.BoxGeometry(36, 0.5, 44), darkStoneMat);
  floor.position.set(0, -0.25, -4);
  floor.receiveShadow = true;
  scene.add(floor);

  // Stepped temple stylobate plinth
  for (let i = 0; i < 3; i++) {
    const step = new THREE.Mesh(
      new THREE.BoxGeometry(11.6 - i * 0.65, 0.28, 22 - i * 0.7),
      stoneMat
    );
    step.position.set(0, 0.14 + i * 0.28, -5);
    step.receiveShadow = true;
    step.castShadow = true;
    scene.add(step);
  }
  const baseY = 0.84;

  // Fluted Doric columns + capitals
  const colGeo = new THREE.CylinderGeometry(0.42, 0.52, 5.4, 20, 1);
  const capGeo = new THREE.BoxGeometry(1.18, 0.26, 1.18);
  const ringGeo = new THREE.TorusGeometry(0.48, 0.07, 10, 20);

  for (let row = 0; row < 6; row++) {
    const z = 3.2 - row * 3.1;
    for (const side of [-1, 1]) {
      const x = side * 3.8;
      const isBroken = side === 1 && row === 1;
      const hScale = isBroken ? 0.58 : 1.0;

      const col = new THREE.Mesh(colGeo, stoneMat);
      col.scale.y = hScale;
      col.position.set(x, baseY + (5.4 * hScale) / 2, z);
      col.castShadow = true;
      col.receiveShadow = true;
      scene.add(col);

      const baseRing = new THREE.Mesh(ringGeo, darkStoneMat);
      baseRing.rotation.x = Math.PI / 2;
      baseRing.position.set(x, baseY + 0.08, z);
      baseRing.receiveShadow = true;
      scene.add(baseRing);

      if (!isBroken) {
        const cap = new THREE.Mesh(capGeo, stoneMat);
        cap.position.set(x, baseY + 5.4 + 0.13, z);
        cap.castShadow = true;
        cap.receiveShadow = true;
        scene.add(cap);
      } else {
        const drum = new THREE.Mesh(
          new THREE.CylinderGeometry(0.44, 0.45, 1.2, 18),
          stoneMat
        );
        drum.rotation.z = Math.PI / 2 - 0.12;
        drum.rotation.y = 0.55;
        drum.position.set(x - 1.1, baseY + 0.42, z + 0.55);
        drum.castShadow = true;
        drum.receiveShadow = true;
        scene.add(drum);
      }
    }
  }

  // Architrave beams
  const leftBeam = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.72, 17.5), stoneMat);
  leftBeam.position.set(-3.8, baseY + 5.9, -4.5);
  leftBeam.castShadow = true;
  leftBeam.receiveShadow = true;
  scene.add(leftBeam);

  const rightBeam = new THREE.Mesh(new THREE.BoxGeometry(1.15, 0.72, 12.2), stoneMat);
  rightBeam.position.set(3.8, baseY + 5.9, -7.2);
  rightBeam.castShadow = true;
  rightBeam.receiveShadow = true;
  scene.add(rightBeam);

  const rearArch = new THREE.Mesh(new THREE.BoxGeometry(9.0, 0.85, 1.2), darkStoneMat);
  rearArch.position.set(0, baseY + 5.95, -12.3);
  rearArch.castShadow = true;
  rearArch.receiveShadow = true;
  scene.add(rearArch);

  const altar = new THREE.Mesh(new THREE.BoxGeometry(1.8, 1.15, 1.2), stoneMat);
  altar.position.set(0, baseY + 0.575, -8.5);
  altar.castShadow = true;
  altar.receiveShadow = true;
  scene.add(altar);

  const flameMat = new THREE.MeshStandardMaterial({
    color: 0xffaa44,
    emissive: 0xff6b1a,
    emissiveIntensity: 2.2,
    roughness: 0.4,
  });
  const brazier = new THREE.Mesh(
    new THREE.CylinderGeometry(0.45, 0.28, 0.34, 16),
    new THREE.MeshStandardMaterial({ color: 0x5c4328, metalness: 0.82, roughness: 0.45 })
  );
  brazier.position.set(0, baseY + 1.32, -8.5);
  brazier.castShadow = true;
  scene.add(brazier);

  const flame = new THREE.Mesh(new THREE.OctahedronGeometry(0.22, 1), flameMat);
  flame.position.set(0, baseY + 1.62, -8.5);
  scene.add(flame);

  // Soft circular radial-alpha dust motes
  const rand = mulberry32(701);
  const dustCount = 420;
  const dustBase = new Float32Array(dustCount * 3);
  const dustPos = new Float32Array(dustCount * 3);
  for (let i = 0; i < dustCount; i++) {
    const x = (rand() - 0.5) * 12;
    const y = baseY + rand() * 6.5;
    const z = -12 + rand() * 19;
    dustBase[i * 3] = dustPos[i * 3] = x;
    dustBase[i * 3 + 1] = dustPos[i * 3 + 1] = y;
    dustBase[i * 3 + 2] = dustPos[i * 3 + 2] = z;
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.BufferAttribute(dustPos, 3));
  const dust = new THREE.Points(
    dustGeo,
    new THREE.PointsMaterial({
      color: 0xffdca8,
      map: softDustTex,
      size: 0.20,
      transparent: true,
      opacity: 0.58,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      sizeAttenuation: true,
    })
  );
  scene.add(dust);

  const hemi = new THREE.HemisphereLight(0x8aa2c8, 0x3b2a1c, 0.58);
  scene.add(hemi);

  const sun = new THREE.DirectionalLight(0xffcb88, 3.2);
  sun.position.set(-14, 9.5, 4);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 42;
  sun.shadow.camera.left = -12;
  sun.shadow.camera.right = 12;
  sun.shadow.camera.top = 12;
  sun.shadow.camera.bottom = -12;
  sun.shadow.bias = -0.0005;
  scene.add(sun);

  const altarLight = new THREE.PointLight(0xff8432, 8.5, 16, 1.8);
  altarLight.position.set(0, baseY + 2.2, -8.5);
  scene.add(altarLight);

  return {
    scene,
    camera,
    update(t) {
      const u = t / 6.0;
      const ease = u * u * (3 - 2 * u);
      camera.position.set(
        Math.sin(t * 0.28) * 1.4 - 0.8 + ease * 1.1,
        2.5 + ease * 0.55 + Math.sin(t * 0.45) * 0.08,
        9.4 - ease * 6.8
      );
      camera.lookAt(0.0 + Math.sin(t * 0.2) * 0.3, 2.75, -6.5);

      const flick = 1.0 + 0.14 * Math.sin(t * 9.3) + 0.08 * Math.sin(t * 17.1);
      flame.scale.set(1.0, flick * 1.15, 1.0);
      flame.rotation.y = t * 2.2;
      altarLight.intensity = 7.8 + 1.8 * Math.sin(t * 11.2);

      const attr = dustGeo.attributes.position;
      for (let i = 0; i < dustCount; i++) {
        const bx = dustBase[i * 3];
        const by = dustBase[i * 3 + 1];
        const bz = dustBase[i * 3 + 2];
        attr.array[i * 3] = bx + Math.sin(t * 0.42 + i * 0.7) * 0.18;
        attr.array[i * 3 + 1] = baseY + ((by - baseY + t * 0.22 + (i % 7) * 0.1) % 6.5);
        attr.array[i * 3 + 2] = bz + Math.cos(t * 0.35 + i * 0.5) * 0.14;
      }
      attr.needsUpdate = true;
    },
  };
}

// ---------------------------------------------------------------------------
// SCENE 2: SPACE — Seamless 3D Planet, Clouds, Atmosphere & Pulled-Back Orbit
// ---------------------------------------------------------------------------
function buildSpaceScene(aspect) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x02040a);
  const camera = new THREE.PerspectiveCamera(38, aspect, 0.1, 200);

  const pTex = makePlanetTextures(512, 256);

  const planetGeo = new THREE.SphereGeometry(2.2, 64, 48);
  const planetMat = new THREE.MeshStandardMaterial({
    map: pTex.map,
    bumpMap: pTex.bumpMap,
    bumpScale: 0.045,
    roughnessMap: pTex.roughnessMap,
    roughness: 0.92,
    metalness: 0.02,
  });
  const planet = new THREE.Mesh(planetGeo, planetMat);
  planet.rotation.z = 0.26;
  scene.add(planet);

  const cloudGeo = new THREE.SphereGeometry(2.248, 56, 40);
  const cloudMat = new THREE.MeshStandardMaterial({
    map: pTex.cloudMap,
    transparent: true,
    opacity: 0.78,
    depthWrite: false,
    roughness: 0.98,
    metalness: 0.0,
  });
  const clouds = new THREE.Mesh(cloudGeo, cloudMat);
  clouds.rotation.z = 0.26;
  scene.add(clouds);

  // Rayleigh Fresnel atmosphere rim glow
  const atmoGeo = new THREE.SphereGeometry(2.38, 56, 40);
  const atmoMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.BackSide,
    uniforms: {
      uSunDir: { value: new THREE.Vector3(1.0, 0.28, 0.45).normalize() },
      uColor: { value: new THREE.Color(0x52adff) },
    },
    vertexShader: `
      varying vec3 vNormal;
      varying vec3 vViewPos;
      void main() {
        vNormal = normalize(normalMatrix * normal);
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vViewPos = -mv.xyz;
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      uniform vec3 uSunDir;
      uniform vec3 uColor;
      varying vec3 vNormal;
      varying vec3 vViewPos;
      void main() {
        vec3 n = normalize(vNormal);
        vec3 v = normalize(vViewPos);
        float rim = pow(clamp(0.76 - dot(-n, v), 0.0, 1.0), 3.2);
        float sunSide = clamp(dot(-n, normalize(uSunDir)) * 0.65 + 0.58, 0.14, 1.0);
        gl_FragColor = vec4(uColor * (1.35 * sunSide), rim * 0.95);
      }
    `,
  });
  scene.add(new THREE.Mesh(atmoGeo, atmoMat));

  // Starfield dome
  const rand = mulberry32(902);
  const starCount = 1600;
  const starPos = new Float32Array(starCount * 3);
  const starCol = new Float32Array(starCount * 3);
  for (let i = 0; i < starCount; i++) {
    const r = 45 + rand() * 55;
    const th = rand() * Math.PI * 2;
    const ph = Math.acos(2 * rand() - 1);
    starPos[i * 3] = r * Math.sin(ph) * Math.cos(th);
    starPos[i * 3 + 1] = r * Math.cos(ph);
    starPos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
    const tint = rand();
    starCol[i * 3] = tint > 0.7 ? 1.0 : 0.82;
    starCol[i * 3 + 1] = tint > 0.35 ? 0.92 : 0.84;
    starCol[i * 3 + 2] = tint < 0.35 ? 1.0 : 0.86;
  }
  const starGeo = new THREE.BufferGeometry();
  starGeo.setAttribute("position", new THREE.BufferAttribute(starPos, 3));
  starGeo.setAttribute("color", new THREE.BufferAttribute(starCol, 3));
  scene.add(
    new THREE.Points(
      starGeo,
      new THREE.PointsMaterial({ size: 0.24, vertexColors: true, transparent: true, opacity: 0.95 })
    )
  );

  // Orbiting reconnaissance satellite
  const satGroup = new THREE.Group();
  const satBody = new THREE.Mesh(
    new THREE.BoxGeometry(0.14, 0.14, 0.22),
    new THREE.MeshStandardMaterial({ color: 0xd9c282, metalness: 0.9, roughness: 0.28 })
  );
  satGroup.add(satBody);
  const panelMat = new THREE.MeshStandardMaterial({ color: 0x1e4a8a, metalness: 0.65, roughness: 0.22 });
  const pLeft = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.015, 0.16), panelMat);
  pLeft.position.x = -0.34;
  const pRight = pLeft.clone();
  pRight.position.x = 0.34;
  satGroup.add(pLeft, pRight);
  scene.add(satGroup);

  const sun = new THREE.DirectionalLight(0xfff4e0, 3.0);
  sun.position.set(10, 3.2, 5.0);
  scene.add(sun);

  scene.add(new THREE.HemisphereLight(0x2d4e80, 0x050912, 0.34));

  return {
    scene,
    camera,
    update(t) {
      const ang = 0.22 + t * 0.18;
      // Pulled back so full sphere + atmosphere glow have generous top/bottom margin
      const dist = 9.4 - (t / 6.0) * 1.0;
      camera.position.set(
        Math.sin(ang) * dist,
        1.15 - (t / 6.0) * 0.38,
        Math.cos(ang) * dist
      );
      camera.lookAt(0, 0, 0);

      planet.rotation.y = t * 0.16;
      clouds.rotation.y = t * 0.24;

      const sAng = 0.8 + t * 0.55;
      satGroup.position.set(
        Math.cos(sAng) * 3.15,
        Math.sin(sAng * 0.8) * 0.55 + 0.35,
        Math.sin(sAng) * 3.15
      );
      satGroup.lookAt(0, 0, 0);
    },
  };
}

// ---------------------------------------------------------------------------
// SCENE 3: ENGINEERING — Interlocking Gears with Unclipped Full Framing
// ---------------------------------------------------------------------------
function buildEngineeringScene(aspect) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0c1118);
  scene.fog = new THREE.Fog(0x0c1118, 14, 34);

  const camera = new THREE.PerspectiveCamera(36, aspect, 0.1, 80);

  const brassTex = makeBrushedMetalTextures([218, 174, 82], 31, 256);
  const titaniumTex = makeBrushedMetalTextures([178, 188, 198], 32, 256);
  const bronzeTex = makeBrushedMetalTextures([168, 118, 72], 33, 256);
  const steelTex = makeBrushedMetalTextures([64, 72, 84], 34, 256);

  const brassMat = new THREE.MeshStandardMaterial({
    map: brassTex.map, roughnessMap: brassTex.roughnessMap, bumpMap: brassTex.bumpMap,
    bumpScale: 0.015, metalness: 0.90, roughness: 0.34,
  });
  const titaniumMat = new THREE.MeshStandardMaterial({
    map: titaniumTex.map, roughnessMap: titaniumTex.roughnessMap, bumpMap: titaniumTex.bumpMap,
    bumpScale: 0.012, metalness: 0.92, roughness: 0.28,
  });
  const bronzeMat = new THREE.MeshStandardMaterial({
    map: bronzeTex.map, roughnessMap: bronzeTex.roughnessMap, bumpMap: bronzeTex.bumpMap,
    bumpScale: 0.016, metalness: 0.86, roughness: 0.38,
  });
  const baseMat = new THREE.MeshStandardMaterial({
    map: steelTex.map, roughnessMap: steelTex.roughnessMap,
    metalness: 0.55, roughness: 0.58,
  });

  const baseplate = new THREE.Mesh(new THREE.BoxGeometry(18, 0.4, 14), baseMat);
  baseplate.position.set(0, -2.1, 0);
  baseplate.receiveShadow = true;
  scene.add(baseplate);

  // Taller backplate so all 3 gears cast full crisp shadows onto steel
  const backplate = new THREE.Mesh(new THREE.BoxGeometry(10.8, 5.6, 0.35), baseMat);
  backplate.position.set(0.45, 0.55, -0.78);
  backplate.receiveShadow = true;
  backplate.castShadow = true;
  scene.add(backplate);

  const mod = 0.14;
  const g1Data = createGearGeometry(24, mod, 0.36, 0.30, 5);
  const g2Data = createGearGeometry(12, mod, 0.42, 0.22, 0);
  const g3Data = createGearGeometry(16, mod, 0.36, 0.24, 4);

  const r1 = g1Data.pitchRadius;
  const r2 = g2Data.pitchRadius;
  const r3 = g3Data.pitchRadius;

  const g1 = new THREE.Mesh(g1Data.geometry, brassMat);
  const g1Pos = new THREE.Vector3(-1.15, 0.15, 0.0);
  g1.position.copy(g1Pos);
  g1.castShadow = true;
  g1.receiveShadow = true;
  scene.add(g1);

  const g2 = new THREE.Mesh(g2Data.geometry, titaniumMat);
  const g2Pos = new THREE.Vector3(g1Pos.x + r1 + r2, g1Pos.y, 0.02);
  g2.position.copy(g2Pos);
  g2.castShadow = true;
  g2.receiveShadow = true;
  scene.add(g2);

  const g3 = new THREE.Mesh(g3Data.geometry, bronzeMat);
  const ang23 = 0.52;
  const g3Pos = new THREE.Vector3(
    g2Pos.x + Math.cos(ang23) * (r2 + r3),
    g2Pos.y + Math.sin(ang23) * (r2 + r3),
    0.0
  );
  g3.position.copy(g3Pos);
  g3.castShadow = true;
  g3.receiveShadow = true;
  scene.add(g3);

  const shaftMat = new THREE.MeshStandardMaterial({ color: 0xd0d6de, metalness: 0.95, roughness: 0.22 });
  for (const [pos, rad] of [[g1Pos, 0.28], [g2Pos, 0.20], [g3Pos, 0.22]]) {
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(rad, rad, 1.5, 24), shaftMat);
    shaft.rotation.x = Math.PI / 2;
    shaft.position.set(pos.x, pos.y, -0.15);
    shaft.castShadow = true;
    shaft.receiveShadow = true;
    scene.add(shaft);
  }

  scene.add(new THREE.HemisphereLight(0x88b0d8, 0x1a1410, 0.62));

  const key = new THREE.DirectionalLight(0xfff5e4, 3.1);
  key.position.set(5.5, 6.8, 6.2);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.camera.near = 1;
  key.shadow.camera.far = 26;
  key.shadow.camera.left = -7;
  key.shadow.camera.right = 7;
  key.shadow.camera.top = 6;
  key.shadow.camera.bottom = -5;
  key.shadow.bias = -0.0005;
  scene.add(key);

  const rim = new THREE.DirectionalLight(0x4cb6ff, 1.6);
  rim.position.set(-6.0, 2.8, -3.2);
  scene.add(rim);

  const warmBounce = new THREE.PointLight(0xffb15c, 4.5, 14);
  warmBounce.position.set(-2.5, -0.8, 4.2);
  scene.add(warmBounce);

  return {
    scene,
    camera,
    update(t) {
      const w1 = t * 0.62;
      g1.rotation.z = w1;
      g2.rotation.z = -w1 * (24 / 12) + Math.PI / 12;
      g3.rotation.z = w1 * (24 / 16) + 0.08;

      const u = t / 6.0;
      const ease = u * u * (3 - 2 * u);
      // Pulled back comfortably so bronze idler & brass master stay 100% inside frame 0–6s
      camera.position.set(
        -1.5 + ease * 3.1,
        1.15 - ease * 0.25 + Math.sin(t * 0.6) * 0.10,
        9.4 - ease * 0.9
      );
      camera.lookAt(0.52, 0.36, 0.0);
    },
  };
}

// ---------------------------------------------------------------------------
// SCENE 4: SCIENCE — Animated 3D Dual-Source Optical Wave Interference Field
// ---------------------------------------------------------------------------
function buildScienceScene(aspect) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x050b14);
  scene.fog = new THREE.FogExp2(0x050b14, 0.055);

  const camera = new THREE.PerspectiveCamera(42, aspect, 0.1, 80);

  const grid = new THREE.GridHelper(22, 22, 0x1a5670, 0x0b2533);
  grid.position.y = -1.15;
  scene.add(grid);

  const segs = 80;
  const waveGeo = new THREE.PlaneGeometry(10.5, 10.5, segs, segs);
  waveGeo.rotateX(-Math.PI / 2);

  const posAttr = waveGeo.attributes.position;
  const baseX = new Float32Array(posAttr.count);
  const baseZ = new Float32Array(posAttr.count);
  const colors = new Float32Array(posAttr.count * 3);
  for (let i = 0; i < posAttr.count; i++) {
    baseX[i] = posAttr.getX(i);
    baseZ[i] = posAttr.getZ(i);
  }
  waveGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));

  const waveMat = new THREE.MeshStandardMaterial({
    vertexColors: true,
    metalness: 0.42,
    roughness: 0.22,
    side: THREE.DoubleSide,
  });
  scene.add(new THREE.Mesh(waveGeo, waveMat));

  const srcA = new THREE.Vector3(-1.8, 0, -0.4);
  const srcB = new THREE.Vector3(1.8, 0, 0.4);
  const probeMat = new THREE.MeshStandardMaterial({
    color: 0x9ef0ff,
    emissive: 0x20c8f0,
    emissiveIntensity: 2.2,
    metalness: 0.6,
    roughness: 0.25,
  });
  for (const s of [srcA, srcB]) {
    const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.11, 2.2, 16), probeMat);
    rod.position.set(s.x, 1.55, s.z);
    scene.add(rod);
    const tip = new THREE.Mesh(new THREE.SphereGeometry(0.18, 20, 16), probeMat);
    tip.position.set(s.x, 0.42, s.z);
    scene.add(tip);
  }

  scene.add(new THREE.HemisphereLight(0x52c8e8, 0x06101c, 0.65));
  const key = new THREE.DirectionalLight(0xa8eeff, 2.8);
  key.position.set(5, 8, 5);
  scene.add(key);

  const accent = new THREE.DirectionalLight(0x3a6aff, 1.6);
  accent.position.set(-6, 4, -5);
  scene.add(accent);

  return {
    scene,
    camera,
    update(t) {
      const k = 3.2;
      const w = 4.6;
      const colAttr = waveGeo.attributes.color;

      for (let i = 0; i < posAttr.count; i++) {
        const x = baseX[i];
        const z = baseZ[i];
        const dA = Math.hypot(x - srcA.x, z - srcA.z);
        const dB = Math.hypot(x - srcB.x, z - srcB.z);
        const yA = Math.sin(k * dA - w * t) / (1.0 + dA * 0.36);
        const yB = Math.sin(k * dB - w * t) / (1.0 + dB * 0.36);
        const y = (yA + yB) * 0.42;
        posAttr.setY(i, y);

        const norm = Math.max(0, Math.min(1, y * 1.15 + 0.48));
        colAttr.array[i * 3] = 0.04 + norm * norm * 0.34;
        colAttr.array[i * 3 + 1] = 0.16 + norm * 0.72;
        colAttr.array[i * 3 + 2] = 0.28 + norm * 0.68;
      }
      posAttr.needsUpdate = true;
      colAttr.needsUpdate = true;
      waveGeo.computeVertexNormals();

      const ang = -0.55 + t * 0.24;
      camera.position.set(
        Math.sin(ang) * 7.8,
        3.9 - (t / 6.0) * 0.75,
        Math.cos(ang) * 7.8
      );
      camera.lookAt(0, -0.15, 0);
    },
  };
}

// ---------------------------------------------------------------------------
// SCENE 5: MYSTERY — Chiaroscuro Desk, Articulated Banker Lamp & Soft Dust
// ---------------------------------------------------------------------------
function buildMysteryScene(aspect, softDustTex) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x060608);
  scene.fog = new THREE.FogExp2(0x080709, 0.072);

  const camera = new THREE.PerspectiveCamera(40, aspect, 0.1, 60);

  const wood = makeWoodTextures(42, 256);
  const woodMat = new THREE.MeshStandardMaterial({
    map: wood.map, bumpMap: wood.bumpMap, bumpScale: 0.025,
    roughnessMap: wood.roughnessMap, roughness: 0.56, metalness: 0.08,
  });
  const brassMat = new THREE.MeshStandardMaterial({
    color: 0xc99c4a, metalness: 0.90, roughness: 0.28,
  });
  const wallMat = new THREE.MeshStandardMaterial({
    color: 0x1e1d20, roughness: 0.94, metalness: 0.05,
  });

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(18, 18), wallMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = -1.6;
  floor.receiveShadow = true;
  scene.add(floor);

  const backWall = new THREE.Mesh(new THREE.BoxGeometry(14, 7, 0.3), wallMat);
  backWall.position.set(0, 1.9, -2.6);
  backWall.receiveShadow = true;
  scene.add(backWall);

  const deskTop = new THREE.Mesh(new THREE.BoxGeometry(5.6, 0.18, 2.5), woodMat);
  deskTop.position.set(0, 0.0, 0);
  deskTop.castShadow = true;
  deskTop.receiveShadow = true;
  scene.add(deskTop);

  for (const sx of [-2.4, 2.4]) {
    const leg = new THREE.Mesh(new THREE.BoxGeometry(0.28, 1.6, 2.1), woodMat);
    leg.position.set(sx, -0.89, 0);
    leg.castShadow = true;
    leg.receiveShadow = true;
    scene.add(leg);
  }

  // Stacked leather archival folios
  const folioColors = [0x4a1f1b, 0x1f332c, 0x362a1d];
  for (let i = 0; i < 3; i++) {
    const book = new THREE.Mesh(
      new THREE.BoxGeometry(0.95 - i * 0.08, 0.14, 1.25 - i * 0.06),
      new THREE.MeshStandardMaterial({ color: folioColors[i], roughness: 0.86, metalness: 0.04 })
    );
    book.position.set(-1.35 + i * 0.06, 0.16 + i * 0.14, -0.15 + i * 0.05);
    book.rotation.y = 0.18 - i * 0.24;
    book.castShadow = true;
    book.receiveShadow = true;
    scene.add(book);
  }

  // Parchment dossier sheet
  const sheet = new THREE.Mesh(
    new THREE.BoxGeometry(0.86, 0.015, 1.12),
    new THREE.MeshStandardMaterial({ color: 0xdcc8a2, roughness: 0.92 })
  );
  sheet.position.set(0.25, 0.10, 0.28);
  sheet.rotation.y = -0.14;
  sheet.receiveShadow = true;
  scene.add(sheet);

  // Magnifying glass prop
  const magRing = new THREE.Mesh(new THREE.TorusGeometry(0.18, 0.024, 12, 24), brassMat);
  magRing.rotation.x = Math.PI / 2;
  magRing.position.set(0.62, 0.12, 0.56);
  magRing.castShadow = true;
  scene.add(magRing);
  const magHandle = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.032, 0.36, 12), woodMat);
  magHandle.rotation.z = Math.PI / 2;
  magHandle.rotation.y = -0.5;
  magHandle.position.set(0.88, 0.12, 0.72);
  magHandle.castShadow = true;
  scene.add(magHandle);

  // Properly articulated antique brass banker lamp assembly
  const lampGroup = new THREE.Group();
  lampGroup.position.set(1.18, 0.09, -0.42);
  scene.add(lampGroup);

  const lampBase = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.34, 0.08, 24), brassMat);
  lampBase.position.set(0, 0.04, 0);
  lampBase.castShadow = true;
  lampGroup.add(lampBase);

  const baseCollar = new THREE.Mesh(new THREE.CylinderGeometry(0.10, 0.14, 0.08, 18), brassMat);
  baseCollar.position.set(0, 0.11, 0);
  lampGroup.add(baseCollar);

  // Curved gooseneck brass arm from stem base up to shade cap
  const armCurve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 0.12, 0),
    new THREE.Vector3(0, 0.92, 0),
    new THREE.Vector3(-0.08, 1.24, 0.04),
    new THREE.Vector3(-0.28, 1.28, 0.12),
  ]);
  const armMesh = new THREE.Mesh(new THREE.TubeGeometry(armCurve, 24, 0.036, 12, false), brassMat);
  armMesh.castShadow = true;
  lampGroup.add(armMesh);

  // Shade pivot assembly cleanly mounted directly beneath the arm tip
  const shadeMount = new THREE.Group();
  shadeMount.position.set(-0.28, 1.24, 0.12);
  shadeMount.rotation.z = -0.18; // faces slightly toward desk center (-x)
  shadeMount.rotation.x = 0.10;
  lampGroup.add(shadeMount);

  const capCollar = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.135, 0.10, 20), brassMat);
  capCollar.position.set(0, 0.0, 0);
  capCollar.castShadow = true;
  shadeMount.add(capCollar);

  const finial = new THREE.Mesh(new THREE.SphereGeometry(0.055, 16, 12), brassMat);
  finial.position.set(0, 0.075, 0);
  shadeMount.add(finial);

  // Smooth curved emerald glass bell shade (LatheGeometry)
  const shadeProfile = [
    new THREE.Vector2(0.115, -0.02),
    new THREE.Vector2(0.24, -0.07),
    new THREE.Vector2(0.36, -0.17),
    new THREE.Vector2(0.45, -0.29),
    new THREE.Vector2(0.47, -0.33),
  ];
  const shadeGeo = new THREE.LatheGeometry(shadeProfile, 28);
  const lampShade = new THREE.Mesh(
    shadeGeo,
    new THREE.MeshStandardMaterial({
      color: 0x1f6443,
      emissive: 0x194d30,
      emissiveIntensity: 0.78,
      roughness: 0.24,
      metalness: 0.14,
      side: THREE.DoubleSide,
    })
  );
  lampShade.castShadow = true;
  shadeMount.add(lampShade);

  // Warm filament bulb seated inside the bell cavity
  const bulb = new THREE.Mesh(
    new THREE.SphereGeometry(0.085, 16, 12),
    new THREE.MeshBasicMaterial({ color: 0xffe4b0 })
  );
  bulb.position.set(0, -0.18, 0);
  shadeMount.add(bulb);

  // Volumetric light cone aligned strictly to the shade's open lower rim
  const coneGeo = new THREE.ConeGeometry(1.45, 2.25, 32, 1, true);
  const coneMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: { uColor: { value: new THREE.Color(0xffc06a) } },
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        vUv = uv;
        vNormal = normalize(normalMatrix * normal);
        vec4 mv = modelViewMatrix * vec4(position, 1.0);
        vView = -mv.xyz;
        gl_Position = projectionMatrix * mv;
      }
    `,
    fragmentShader: `
      uniform vec3 uColor;
      varying vec2 vUv;
      varying vec3 vNormal;
      varying vec3 vView;
      void main() {
        float edge = pow(abs(dot(normalize(vNormal), normalize(vView))), 1.55);
        float vertical = smoothstep(0.0, 0.88, vUv.y) * smoothstep(1.0, 0.80, vUv.y);
        float alpha = edge * vertical * 0.24;
        gl_FragColor = vec4(uColor, alpha);
      }
    `,
  });
  const beam = new THREE.Mesh(coneGeo, coneMat);
  beam.position.set(0, -1.25, 0);
  shadeMount.add(beam);

  // Soft radial-alpha atmospheric dust motes
  const rand = mulberry32(440);
  const mCount = 260;
  const mBase = new Float32Array(mCount * 3);
  const mPos = new Float32Array(mCount * 3);
  for (let i = 0; i < mCount; i++) {
    const x = -1.3 + rand() * 2.8;
    const y = 0.12 + rand() * 1.6;
    const z = -0.8 + rand() * 1.7;
    mBase[i * 3] = mPos[i * 3] = x;
    mBase[i * 3 + 1] = mPos[i * 3 + 1] = y;
    mBase[i * 3 + 2] = mPos[i * 3 + 2] = z;
  }
  const mGeo = new THREE.BufferGeometry();
  mGeo.setAttribute("position", new THREE.BufferAttribute(mPos, 3));
  scene.add(
    new THREE.Points(
      mGeo,
      new THREE.PointsMaterial({
        color: 0xffd79e,
        map: softDustTex,
        size: 0.088,
        transparent: true,
        opacity: 0.48,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        sizeAttenuation: true,
      })
    )
  );

  // Chiaroscuro lighting
  const spot = new THREE.SpotLight(0xffbd68, 19.0, 12, Math.PI / 3.1, 0.55, 1.5);
  spot.position.set(0.86, 1.15, -0.28);
  spot.target.position.set(0.18, 0.0, 0.24);
  spot.castShadow = true;
  spot.shadow.mapSize.set(1024, 1024);
  spot.shadow.bias = -0.0004;
  scene.add(spot, spot.target);

  const moon = new THREE.DirectionalLight(0x4a6aa0, 0.68);
  moon.position.set(-5.0, 3.8, -1.5);
  scene.add(moon);

  scene.add(new THREE.AmbientLight(0x141218, 0.35));

  return {
    scene,
    camera,
    update(t) {
      const u = t / 6.0;
      const ease = u * u * (3 - 2 * u);
      camera.position.set(
        -1.35 + ease * 1.65,
        1.15 - ease * 0.22,
        4.15 - ease * 1.15
      );
      camera.lookAt(0.28, 0.38, -0.05);

      const attr = mGeo.attributes.position;
      for (let i = 0; i < mCount; i++) {
        attr.array[i * 3] = mBase[i * 3] + Math.sin(t * 0.5 + i * 0.9) * 0.08;
        attr.array[i * 3 + 1] = 0.12 + ((mBase[i * 3 + 1] + t * 0.12 + i * 0.01) % 1.6);
        attr.array[i * 3 + 2] = mBase[i * 3 + 2] + Math.cos(t * 0.4 + i * 0.7) * 0.06;
      }
      attr.needsUpdate = true;
    },
  };
}

// ---------------------------------------------------------------------------
// Global Deterministic Harness API
// ---------------------------------------------------------------------------
let renderer = null;
let scenes = null;
let gl = null;
let pixelBuffer = null;
let outW = 1280;
let outH = 720;

window.__initEngine = function (width, height) {
  const t0 = performance.now();
  outW = width;
  outH = height;
  const aspect = width / height;

  if (renderer) {
    renderer.dispose();
  }
  renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: false,
    preserveDrawingBuffer: true,
    powerPreference: "high-performance",
  });
  renderer.setPixelRatio(1);
  renderer.setSize(width, height, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  document.body.innerHTML = "";
  document.body.appendChild(renderer.domElement);

  gl = renderer.getContext();
  const dbg = gl.getExtension("WEBGL_debug_renderer_info");
  const webglInfo = {
    version: gl.getParameter(gl.VERSION),
    vendor: dbg ? gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) : gl.getParameter(gl.VENDOR),
    renderer: dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER),
    maxTextureSize: gl.getParameter(gl.MAX_TEXTURE_SIZE),
    threeVersion: THREE.REVISION,
  };

  const softDustTex = makeSoftParticleTexture(64);
  scenes = {
    history: buildHistoryScene(aspect, softDustTex),
    space: buildSpaceScene(aspect),
    engineering: buildEngineeringScene(aspect),
    science: buildScienceScene(aspect),
    mystery: buildMysteryScene(aspect, softDustTex),
  };

  const tScenesDone = performance.now();

  for (const name of Object.keys(scenes)) {
    const s = scenes[name];
    s.update(0.0);
    renderer.compile(s.scene, s.camera);
    renderer.render(s.scene, s.camera);
  }
  gl.finish();
  const tCompileDone = performance.now();

  pixelBuffer = new Uint8Array(width * height * 4);

  return {
    webglInfo,
    sceneInitMs: tScenesDone - t0,
    shaderCompileMs: tCompileDone - tScenesDone,
    totalInitMs: tCompileDone - t0,
    sceneNames: Object.keys(scenes),
  };
};

window.__renderAt = function (sceneName, localTimeSec) {
  const s = scenes[sceneName];
  if (!s) throw new Error(`Unknown scene: ${sceneName}`);
  s.update(localTimeSec);
  renderer.render(s.scene, s.camera);
  gl.readPixels(0, 0, outW, outH, gl.RGBA, gl.UNSIGNED_BYTE, pixelBuffer);
  let bin = "";
  const chunk = 0x8000;
  for (let i = 0; i < pixelBuffer.length; i += chunk) {
    bin += String.fromCharCode.apply(null, pixelBuffer.subarray(i, i + chunk));
  }
  return btoa(bin);
};

window.__renderReady = true;
