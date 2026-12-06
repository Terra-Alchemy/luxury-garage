import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';

// Geometry helpers. Every solid is a closed box, lathe or loft so the level cut can cap it (see
// the stencil poche in engine.ts). Large surfaces are subdivided so the per-vertex daylight bake
// (bake.ts) has enough samples to show the light falling across a wall or floor.

const m4 = new THREE.Matrix4();
const q = new THREE.Quaternion();
const e = new THREE.Euler();
const v = new THREE.Vector3();
const one = new THREE.Vector3(1, 1, 1);

/** Normalise a geometry for merging: position + normal (+ color), always indexed, no uv. */
export function prep(g: THREE.BufferGeometry, color?: THREE.Color) {
  for (const k of Object.keys(g.attributes)) if (k !== 'position' && k !== 'normal' && k !== 'color') g.deleteAttribute(k);
  if (!g.attributes.normal) g.computeVertexNormals();
  if (!g.index) {
    const n = g.attributes.position.count, idx = new Uint32Array(n);
    for (let i = 0; i < n; i++) idx[i] = i;
    g.setIndex(new THREE.BufferAttribute(idx, 1));
  }
  if (color) {
    const n = g.attributes.position.count, c = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) c.set([color.r, color.g, color.b], i * 3);
    g.setAttribute('color', new THREE.BufferAttribute(c, 3));
  }
  return g;
}

export const seg = (len: number, cell: number) => (cell > 0 ? Math.max(1, Math.min(60, Math.ceil(len / cell))) : 1);

/** Box between two corners, subdivided to `cell` metres when cell > 0. */
export function boxMM(x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, cell = 0) {
  const w = Math.abs(x1 - x0), h = Math.abs(y1 - y0), d = Math.abs(z1 - z0);
  const g = new THREE.BoxGeometry(w, h, d, seg(w, cell), seg(h, cell), seg(d, cell));
  g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  return g;
}

export type Xf = {p?: [number, number, number]; r?: [number, number, number]; s?: [number, number, number]};
export function xf(g: THREE.BufferGeometry, t: Xf) {
  e.set(...(t.r ?? [0, 0, 0]));
  q.setFromEuler(e);
  m4.compose(v.set(...(t.p ?? [0, 0, 0])), q, t.s ? new THREE.Vector3(...t.s) : one);
  return g.applyMatrix4(m4);
}

/**
 * A rectangle in a wall plane, minus rectangular holes, as solid boxes. (u, v) are the wall's
 * along and up coordinates; `place` turns a box [u0,u1]x[v0,v1]x[t0,t1] into world coordinates.
 * The free area is cut into a grid on the hole edges, and runs of free cells in a row are merged.
 */
export function holeyPanel(u0: number, u1: number, v0: number, v1: number, holes: [number, number, number, number][], cell: number,
  place: (a0: number, a1: number, b0: number, b1: number) => THREE.BufferGeometry) {
  const us = [...new Set([u0, u1, ...holes.flatMap(h => [h[0], h[1]])])].filter(x => x >= u0 && x <= u1).sort((a, b) => a - b);
  const vs = [...new Set([v0, v1, ...holes.flatMap(h => [h[2], h[3]])])].filter(x => x >= v0 && x <= v1).sort((a, b) => a - b);
  const out: THREE.BufferGeometry[] = [];
  for (let j = 0; j < vs.length - 1; j++) {
    let start: number | null = null;
    for (let i = 0; i <= us.length - 1; i++) {
      const free = i < us.length - 1 && !holes.some(h => (us[i] + us[i + 1]) / 2 > h[0] && (us[i] + us[i + 1]) / 2 < h[1] && (vs[j] + vs[j + 1]) / 2 > h[2] && (vs[j] + vs[j + 1]) / 2 < h[3]);
      if (free && start === null) start = us[i];
      if (!free && start !== null) { out.push(place(start, us[i], vs[j], vs[j + 1])); start = null; }
    }
  }
  void cell;
  return out;
}

export type PartKey = string;

/** Collects geometry by material key, then merges each key into one mesh. */
export class Parts {
  map = new Map<PartKey, THREE.BufferGeometry[]>();
  constructor(private colors = false) {}
  add(key: PartKey, g: THREE.BufferGeometry | THREE.BufferGeometry[], color?: THREE.ColorRepresentation) {
    const list = this.map.get(key) ?? [];
    for (const x of Array.isArray(g) ? g : [g]) list.push(prep(x, this.colors ? new THREE.Color(color ?? 0xffffff) : undefined));
    this.map.set(key, list);
  }
  box(key: PartKey, x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, cell = 0, color?: THREE.ColorRepresentation) {
    this.add(key, boxMM(x0, y0, z0, x1, y1, z1, cell), color);
  }
  merged(key: PartKey) {
    const list = this.map.get(key);
    return list && list.length ? mergeGeometries(list, false) : null;
  }
  meshes(mats: (key: PartKey) => THREE.Material) {
    const out: THREE.Mesh[] = [];
    for (const key of this.map.keys()) {
      const g = this.merged(key);
      if (!g) continue;
      g.computeBoundingBox(); g.computeBoundingSphere();
      const m = new THREE.Mesh(g, mats(key));
      m.name = key;
      out.push(m);
    }
    return out;
  }
}

/** Cylinder along an axis between two points. */
export function rod(a: THREE.Vector3Like, b: THREE.Vector3Like, r: number, n = 12) {
  const A = new THREE.Vector3().copy(a), B = new THREE.Vector3().copy(b);
  const len = A.distanceTo(B);
  const g = new THREE.CylinderGeometry(r, r, len, n);
  q.setFromUnitVectors(new THREE.Vector3(0, 1, 0), B.clone().sub(A).normalize());
  m4.compose(A.add(B).multiplyScalar(0.5), q, one);
  return g.applyMatrix4(m4);
}
