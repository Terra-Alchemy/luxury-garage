/// <reference lib="webworker" />
import * as THREE from 'three';
import {MeshBVH} from 'three-mesh-bvh';

// Ray casting for the daylight bake (bake.ts), run in a pool of workers. Each worker holds a BVH
// of the static building (every vertex of it is a bake point) and one of its glass.
//  sky:   for each point, rays over the cosine-weighted hemisphere: the CIE overcast sky seen
//         through openings (x 0.7 through glass), the unobstructed total for normalising, and
//         for each ray that hits the building, the vertex it hit (for interreflection in bake.ts).
//  sun:   direct sun on each point: n.s, shadowed by the building, x 0.7 through glass.
//  probe: the same gathering over the full sphere at points on the moving parts, using the
//         baked field and boxes for the cars and lifts.

const TAU = 0.7;         // glass transmittance
const GROUND = 0.5;      // radiance of open ground, relative to the zenith sky
const RHO = 0.7;         // clay albedo

let pos: Float32Array, nrm: Float32Array, bvh: MeshBVH, glass: MeshBVH | null = null;
let field: {sky: Float32Array; sun: Float32Array} | null = null;
const ray = new THREE.Ray();
const sky = (dy: number) => (dy >= 0 ? (1 + 2 * dy) / 3 : GROUND);

function geom(p: Float32Array, idx: Uint32Array) {
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(p, 3));
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  return g;
}

/** Vertex of the hit triangle nearest the hit point. */
function nearest(hit: {face?: {a: number; b: number; c: number} | null; barycoord?: THREE.Vector3}) {
  const f = hit.face!, w = hit.barycoord;
  if (!w) return f.a;
  return w.x >= w.y && w.x >= w.z ? f.a : w.y >= w.z ? f.b : f.c;
}

function frame(n: THREE.Vector3, t: THREE.Vector3, b: THREE.Vector3) {
  if (Math.abs(n.y) < 0.9) t.set(0, 1, 0).cross(n).normalize(); else t.set(1, 0, 0).cross(n).normalize();
  b.copy(n).cross(t);
}

const hash = (i: number) => { let x = Math.imul(i ^ 0x9e3779b9, 0x85ebca6b); x ^= x >>> 13; x = Math.imul(x, 0xc2b2ae35); x ^= x >>> 16; return (x >>> 0) / 4294967296; };

function skyTask(points: Float32Array, normals: Float32Array, S: number, offset: number, id: number) {
  const n = points.length / 3;
  const direct = new Float32Array(n), open = new Float32Array(n), hits = new Int32Array(n * S);
  const N = new THREE.Vector3(), T = new THREE.Vector3(), B = new THREE.Vector3(), d = new THREE.Vector3(), o = new THREE.Vector3();
  const rows = Math.round(Math.sqrt(S)), cols = Math.ceil(S / rows);
  let last = performance.now();
  for (let i = 0; i < n; i++) {
    N.set(normals[i * 3], normals[i * 3 + 1], normals[i * 3 + 2]).normalize();
    frame(N, T, B);
    o.set(points[i * 3], points[i * 3 + 1], points[i * 3 + 2]).addScaledVector(N, 0.012);
    const rot = hash(i + offset) * Math.PI * 2, jit = hash(i * 7 + offset + 3);
    let sumD = 0, sumO = 0;
    for (let k = 0; k < S; k++) {
      // Stratified cosine-weighted direction, rotated per point.
      const r1 = ((k % cols) + (hash(k * 13 + i) * 0.8 + 0.1)) / cols, r2 = (Math.floor(k / cols) + jit) / rows;
      const ph = 2 * Math.PI * r1 + rot, rr = Math.sqrt(Math.min(r2, 0.9999));
      const x = rr * Math.cos(ph), y = rr * Math.sin(ph), z = Math.sqrt(1 - rr * rr);
      d.copy(T).multiplyScalar(x).addScaledVector(B, y).addScaledVector(N, z).normalize();
      const L = sky(d.y);
      sumO += L;
      ray.set(o, d);
      const hit = bvh.raycastFirst(ray, THREE.DoubleSide, 0, 120) as any;
      if (hit) { hits[i * S + k] = nearest(hit); continue; }
      hits[i * S + k] = -1;
      const tg = glass && glass.raycastFirst(ray, THREE.DoubleSide, 0, 120) ? TAU : 1;
      sumD += L * tg;
    }
    direct[i] = sumD / S; open[i] = sumO / S;
    if ((i & 255) === 0 && performance.now() - last > 120) { last = performance.now(); postMessage({type: 'progress', id, done: i, total: n}); }
  }
  return {direct, open, hits};
}

function sunTask(points: Float32Array, normals: Float32Array, dir: [number, number, number]) {
  const n = points.length / 3, out = new Float32Array(n);
  const s = new THREE.Vector3(...dir).normalize(), o = new THREE.Vector3();
  if (s.y <= 0) return out;
  for (let i = 0; i < n; i++) {
    const c = normals[i * 3] * s.x + normals[i * 3 + 1] * s.y + normals[i * 3 + 2] * s.z;
    if (c <= 0) continue;
    o.set(points[i * 3] + normals[i * 3] * 0.012, points[i * 3 + 1] + normals[i * 3 + 1] * 0.012, points[i * 3 + 2] + normals[i * 3 + 2] * 0.012);
    ray.set(o, s);
    if (bvh.raycastFirst(ray, THREE.DoubleSide, 0, 120)) continue;
    out[i] = c * (glass && glass.raycastFirst(ray, THREE.DoubleSide, 0, 120) ? TAU : 1);
  }
  return out;
}

function probeTask(points: Float32Array, boxes: Float32Array, S: number) {
  const n = points.length / 3, skyOut = new Float32Array(n), sunOut = new Float32Array(n);
  const bx: THREE.Box3[] = [];
  for (let i = 0; i < boxes.length; i += 6) bx.push(new THREE.Box3(new THREE.Vector3(boxes[i], boxes[i + 1], boxes[i + 2]), new THREE.Vector3(boxes[i + 3], boxes[i + 4], boxes[i + 5])));
  const d = new THREE.Vector3(), o = new THREE.Vector3(), tmp = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    o.set(points[i * 3], points[i * 3 + 1], points[i * 3 + 2]);
    let sumS = 0, sumO = 0, sumSun = 0;
    for (let k = 0; k < S; k++) {
      // Fibonacci sphere.
      const y = 1 - (2 * (k + 0.5)) / S, r = Math.sqrt(1 - y * y), ph = k * 2.399963 + i;
      d.set(r * Math.cos(ph), y, r * Math.sin(ph));
      const L = sky(d.y);
      sumO += L;
      ray.set(o, d);
      const hit = bvh.raycastFirst(ray, THREE.DoubleSide, 0, 120) as any;
      let near = hit ? hit.distance : Infinity, boxHit = false;
      for (const b of bx) {
        if (b.containsPoint(o)) continue;
        if (ray.intersectBox(b, tmp)) { const t = tmp.distanceTo(o); if (t < near) { near = t; boxHit = true; } }
      }
      if (boxHit) { sumS += RHO * 0.25; continue; }
      if (hit) {
        const v = nearest(hit);
        if (field) { sumS += RHO * field.sky[v]; sumSun += RHO * field.sun[v]; }
        continue;
      }
      sumS += L * (glass && glass.raycastFirst(ray, THREE.DoubleSide, 0, 120) ? TAU : 1);
    }
    skyOut[i] = sumS / Math.max(sumO, 1e-6);
    sunOut[i] = (2 * sumSun) / S;
  }
  return {sky: skyOut, sun: sunOut};
}

onmessage = (e: MessageEvent) => {
  const m = e.data;
  if (m.type === 'init') {
    pos = m.pos; nrm = m.nrm;
    bvh = new MeshBVH(geom(pos, m.idx));
    glass = m.gpos.length ? new MeshBVH(geom(m.gpos, m.gidx)) : null;
    postMessage({type: 'ready'});
  } else if (m.type === 'sky') {
    const pts = m.points ?? pos.subarray(m.start * 3, m.end * 3), nn = m.normals ?? nrm.subarray(m.start * 3, m.end * 3);
    const r = skyTask(pts, nn, m.S, m.start ?? 0, m.id);
    postMessage({type: 'sky', id: m.id, ...r}, [r.direct.buffer, r.open.buffer, r.hits.buffer]);
  } else if (m.type === 'sun') {
    const out = sunTask(pos.subarray(m.start * 3, m.end * 3), nrm.subarray(m.start * 3, m.end * 3), m.dir);
    postMessage({type: 'sun', id: m.id, out}, [out.buffer]);
  } else if (m.type === 'field') {
    field = {sky: m.sky, sun: m.sun};
  } else if (m.type === 'probe') {
    const r = probeTask(m.points, m.boxes, m.S);
    postMessage({type: 'probe', id: m.id, ...r}, [r.sky.buffer, r.sun.buffer]);
  }
};
