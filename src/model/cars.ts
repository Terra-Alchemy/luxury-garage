import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {boxMM, Parts, prep, rod, xf} from './geo.ts';
import {H as CEIL, LIFT_TOP_RAISED, LIFT_UNDER, ftIn} from './layout.ts';
import {TONES} from './materials.ts';
import {wheelParts} from './wheel.ts';

// Eight cars as white clay massing models, built from published dimensions (length, width,
// height, wheelbase, overhang, wheel sizes) and a side silhouette. The body is a loft: stations
// along the length, each a cross-section from the rocker up the flank to the shoulder, then the
// glasshouse or hood crown. Wheel arches cut up into the lower body, fenders rise over the wheels,
// and the glass, lights and intakes are coloured regions of the body. Each car then gets the parts
// that make it recognisable: a wing, a grille, a spare wheel. Nose points to -z.

export type Level = 'upper' | 'lower';
export type CarSpec = {
  id: string; name: string; make: string; model: string;
  L: number; W: number; H: number; wb: number; foh: number; clear: number;
  wf: [number, number, number]; wr: [number, number, number]; // tire diameter, width, rim diameter
  top: [number, number][];        // side silhouette: (fraction of length from the nose, height m)
  belt: [number, number];         // beltline height at nose and tail
  cabin: [number, number, number, number]; // windshield base, roof front, roof back, rear glass end
  sideEnd?: number;               // where the side glass stops (default mid rear glass)
  cabinHW: number;                // roof half-width as a fraction of half the body width
  plan: [number, number][];       // plan half-width fraction along the length
  box?: number;                   // 0 rounded .. 1 slab-sided
  pillars?: number[];
  spokes?: number; twin?: boolean;
  bay: number; level: Level;
  note: string;
  regions?: (r: Region) => number | null;
  extras?: (k: Kit) => void;
};

type Region = {s: number; u: number; lat: number; hw: number; y: number; top: number; belt: number};

const LIGHT = 0xdbe5e6;
/** Roof height of a car on the raised lift, and the gap over a car parked under it. */
const onLift = (h: number) => ftIn(LIFT_TOP_RAISED + h);
const under = (h: number) => ftIn(LIFT_UNDER - h);

// ---- interpolation -----------------------------------------------------------------------------
function pchip(pts: [number, number][]) {
  const n = pts.length, x = pts.map(p => p[0]), y = pts.map(p => p[1]);
  const h: number[] = [], d: number[] = [], m: number[] = new Array(n);
  for (let i = 0; i < n - 1; i++) { h[i] = x[i + 1] - x[i]; d[i] = (y[i + 1] - y[i]) / h[i]; }
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) {
    if (d[i - 1] * d[i] <= 0) m[i] = 0;
    else { const w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1]; m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]); }
  }
  return (s: number) => {
    s = Math.min(Math.max(s, x[0]), x[n - 1]);
    let i = 0;
    while (i < n - 2 && s > x[i + 1]) i++;
    const t = (s - x[i]) / h[i], t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * y[i] + (t3 - 2 * t2 + t) * h[i] * m[i] + (-2 * t3 + 3 * t2) * y[i + 1] + (t3 - t2) * h[i] * m[i + 1];
  };
}
const lerp = THREE.MathUtils.lerp;
const smooth = (a: number, b: number, x: number) => THREE.MathUtils.smoothstep(x, a, b);

// ---- body ------------------------------------------------------------------------------------
export class Kit {
  parts = new Parts(true);
  top: (s: number) => number;
  beltLine: (s: number) => number;
  planF: (s: number) => number;
  constructor(public c: CarSpec) {
    this.top = pchip(c.top);
    this.planF = pchip(c.plan);
    this.beltLine = s => lerp(c.belt[0], c.belt[1], s);
  }
  z(s: number) { return -this.c.L / 2 + s * this.c.L; }
  hw(s: number) { return this.c.W / 2 * this.planF(s); }
  axles() { const c = this.c; return [{s: c.foh / c.L, w: c.wf}, {s: (c.foh + c.wb) / c.L, w: c.wr}]; }
  belt(s: number) { return Math.min(this.beltLine(s), this.top(s) - 0.02); }
  /** Height of the fender line: the belt, raised over each wheel. */
  fender(s: number) {
    let y = this.belt(s);
    for (const a of this.axles()) {
      const R = a.w[0] / 2, Ra = R + 0.09, dz = (s - a.s) * this.c.L;
      if (Math.abs(dz) < Ra) y = Math.max(y, R + Math.sqrt(Ra * Ra - dz * dz) - 0.02);
    }
    return y;
  }
  bot(s: number) {
    const c = this.c;
    let b = c.clear + 0.18 * (1 - smooth(0, 0.07, s)) + 0.22 * smooth(0.93, 1, s);
    for (const a of this.axles()) {
      const R = a.w[0] / 2, Ra = R + 0.035, dz = (s - a.s) * c.L;
      if (Math.abs(dz) < Ra) b = Math.max(b, R + Math.sqrt(Ra * Ra - dz * dz));
    }
    return Math.min(b, this.fender(s) - 0.06);
  }
  cabinF(s: number) { return smooth(0.06, 0.2, this.top(s) - this.belt(s)); }
  /** Half cross-section from bottom centre to top centre: 11 (lateral, height) points. */
  half(s: number): [number, number][] {
    const c = this.c, b = c.box ?? 0, hw = this.hw(s), top = this.top(s), belt = this.fender(s), bot = this.bot(s);
    const ls = belt - bot, g = top - belt;
    const thw = lerp(hw * 0.86, c.cabinHW * c.W / 2, this.cabinF(s));
    return [
      [0, bot],
      [lerp(0.78, 0.92, b) * hw, bot],
      [lerp(0.95, 0.995, b) * hw, bot + lerp(0.12, 0.03, b) * ls],
      [hw, bot + 0.45 * ls],
      [lerp(0.985, 1, b) * hw, bot + 0.82 * ls],
      [lerp(0.95, 0.99, b) * hw, belt],
      [lerp(lerp(0.93, 0.985, b) * hw, thw, 0.5), belt + 0.45 * g],
      [thw, belt + lerp(0.82, 0.94, b) * g],
      [lerp(0.8, 0.94, b) * thw, belt + lerp(0.965, 0.995, b) * g],
      [lerp(0.42, 0.62, b) * thw, top - 0.002],
      [0, top],
    ];
  }
  /** Outer lateral of the body at height y (for parts placed on the flank). */
  latAt(s: number, y: number) {
    const p = this.half(s);
    let best = 0;
    for (let i = 0; i < p.length - 1; i++) {
      const [x0, y0] = p[i], [x1, y1] = p[i + 1];
      if ((y - y0) * (y - y1) <= 0 && y0 !== y1) best = Math.max(best, lerp(x0, x1, (y - y0) / (y1 - y0)));
    }
    return best;
  }
  add(g: THREE.BufferGeometry, color: THREE.ColorRepresentation = TONES.car) { this.parts.add('car', g, color); }
  box(x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, color: THREE.ColorRepresentation = TONES.car) { this.add(boxMM(x0, y0, z0, x1, y1, z1), color); }
  mirror(g: () => THREE.BufferGeometry, color: THREE.ColorRepresentation = TONES.car) { this.add(g(), color); this.add(g().scale(-1, 1, 1).applyMatrix4(new THREE.Matrix4()), color); }
  both(f: (side: number) => void) { f(1); f(-1); }

  loft() {
    const c = this.c, NS = 110, M = 44;
    const rings: THREE.Vector3[][] = [], us: number[] = [];
    for (let j = 0; j < M; j++) us.push((j / M) * 20);
    const ss: number[] = [];
    for (let i = 0; i <= NS; i++) ss.push(0.5 - 0.5 * Math.cos(Math.PI * i / NS));
    for (const s of ss) {
      const h = this.half(s), z = this.z(s);
      const loop = [...h.map(([x, y]) => new THREE.Vector3(x, y, z)), ...h.slice(1, -1).reverse().map(([x, y]) => new THREE.Vector3(-x, y, z))];
      const curve = new THREE.CatmullRomCurve3(loop, true, 'centripetal');
      rings.push(us.map(u => curve.getPoint(u / 20)));
    }
    const pos: number[] = [], col: number[] = [], idx: number[] = [];
    const color = new THREE.Color();
    const regions = c.regions;
    const [w0, w1, r0, r1] = c.cabin, sideEnd = c.sideEnd ?? (r0 + r1) / 2;
    ss.forEach((s, i) => {
      const top = this.top(s), belt = this.belt(s), hw = this.hw(s), cab = this.cabinF(s);
      rings[i].forEach((p, j) => {
        pos.push(p.x, p.y, p.z);
        const t = us[j], u = t <= 10 ? t : 20 - t, lat = Math.abs(p.x);
        let tone: number = TONES.car;
        const region: Region = {s, u, lat, hw, y: p.y, top, belt};
        const custom = regions?.(region);
        const pillar = (c.pillars ?? []).some(q => Math.abs(s - q) < 0.012);
        if (custom != null) tone = custom;
        else if (cab > 0.5 && s > w0 + 0.01 && s < sideEnd && u > 5.55 && u < 7.75 && p.y > belt + 0.03 && !pillar) tone = TONES.carGlass;
        else if (s > w0 + 0.004 && s < w1 && u >= 6.3) tone = TONES.carGlass;
        else if (s > r0 && s < r1 - 0.004 && u >= 6.3) tone = TONES.carGlass;
        else if (s < 0.07 && u > 4.6 && u < 8.6 && lat > 0.42 * hw && lat < 0.9 * hw) tone = LIGHT;
        else if (s > 0.975 && u > 4.2 && u < 7.2 && lat > 0.3 * hw) tone = LIGHT;
        else if (u < 1.4) tone = TONES.carDark;
        color.set(tone);
        col.push(color.r, color.g, color.b);
      });
    });
    const at = (i: number, j: number) => i * M + (j % M);
    for (let i = 0; i < NS; i++) for (let j = 0; j < M; j++) {
      const a = at(i, j), b = at(i + 1, j), cc = at(i + 1, j + 1), d = at(i, j + 1);
      idx.push(a, d, b, b, d, cc);
    }
    // End caps.
    for (const [i, sign] of [[0, -1], [NS, 1]] as const) {
      const ctr = rings[i].reduce((m, p) => m.add(p), new THREE.Vector3()).multiplyScalar(1 / M);
      const ci = pos.length / 3;
      pos.push(ctr.x, ctr.y, ctr.z);
      color.set(i === 0 ? TONES.car : TONES.car); col.push(color.r, color.g, color.b);
      for (let j = 0; j < M; j++) sign < 0 ? idx.push(ci, at(i, j + 1), at(i, j)) : idx.push(ci, at(i, j), at(i, j + 1));
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
    g.setIndex(idx);
    g.computeVertexNormals();
    this.parts.add('car', g); // already coloured
    const list = this.parts.map.get('car')!;
    list[list.length - 1] = g;

    // Wheel tubs, so you don't see through the arches.
    for (const a of this.axles()) {
      const R = a.w[0] / 2, Ra = R + 0.03, z = this.z(a.s), hw = this.hw(a.s) - a.w[1] - 0.06;
      this.box(-hw, c.clear + 0.04, z - Ra * 0.9, hw, Math.min(this.fender(a.s) - 0.04, R + Ra - 0.03), z + Ra * 0.9, TONES.carDark);
    }
    // Mirrors.
    const sm = w0 + 0.035;
    this.both(sd => {
      const y = this.belt(sm) + 0.1, x = this.latAt(sm, this.belt(sm) + 0.05);
      this.add(xf(new THREE.SphereGeometry(0.08, 14, 10), {p: [sd * (x + 0.12), y, this.z(sm) + 0.02], s: [1.2, 0.7, 0.9]}));
      this.add(rod({x: sd * x * 0.98, y: y - 0.04, z: this.z(sm) + 0.04}, {x: sd * (x + 0.08), y, z: this.z(sm) + 0.03}, 0.015, 6));
    });
  }

  wheel(axle: {s: number; w: [number, number, number]}) {
    const [d, w, rim] = axle.w, p = wheelParts(d, w, rim, this.c.spokes ?? 10, this.c.twin);
    const gs = [...p.tire.map(g => prep(g, new THREE.Color(TONES.rubber))), ...p.rim.map(g => prep(g, new THREE.Color(TONES.rim))), ...p.metal.map(g => prep(g, new THREE.Color(TONES.carDark)))];
    return mergeGeometries(gs, false)!;
  }
}

/** Build a car: a group with the body mesh and four wheel spinners. */
export function buildCar(c: CarSpec, mat: THREE.Material) {
  const k = new Kit(c);
  k.loft();
  c.extras?.(k);
  const group = new THREE.Group();
  group.name = c.id;
  const body = new THREE.Mesh(k.parts.merged('car')!, mat);
  body.name = `${c.id}-body`;
  group.add(body);
  const wheels: THREE.Object3D[] = [];
  for (const a of k.axles()) {
    const g = k.wheel(a), R = a.w[0] / 2, x = k.hw(a.s) - a.w[1] / 2 - 0.02;
    for (const side of [1, -1]) {
      const spin = new THREE.Group();
      spin.position.set(side * x, R, k.z(a.s));
      const m = new THREE.Mesh(g, mat);
      if (side < 0) m.rotation.y = Math.PI;
      spin.add(m);
      spin.userData.radius = R;
      group.add(spin);
      wheels.push(spin);
    }
  }
  return {group, body, wheels};
}

// ---- the eight cars ------------------------------------------------------------------------
const dark = TONES.carDark;

export const CARS: CarSpec[] = [
  {
    id: 'cullinan', name: 'Rolls-Royce Cullinan', make: 'Rolls-Royce', model: 'Cullinan',
    L: 5.341, W: 2.0, H: 1.835, wb: 3.295, foh: 0.92, clear: 0.2,
    wf: [0.82, 0.285, 0.559], wr: [0.82, 0.285, 0.559], spokes: 7, twin: true,
    top: [[0, 0.86], [0.02, 1.0], [0.08, 1.06], [0.22, 1.1], [0.27, 1.13], [0.36, 1.72], [0.42, 1.82], [0.5, 1.835], [0.8, 1.82], [0.93, 1.75], [0.975, 1.62], [0.995, 1.3], [1, 1.05]],
    belt: [1.06, 1.14], cabin: [0.27, 0.38, 0.9, 0.985], sideEnd: 0.93, cabinHW: 0.8, pillars: [0.55, 0.76],
    plan: [[0, 0.84], [0.02, 0.95], [0.08, 1], [0.92, 1], [0.985, 0.97], [1, 0.92]], box: 0.55,
    bay: 1, level: 'upper', note: `Tallest car: rides on the lift, roof ${onLift(1.835)} above the floor.`,
    regions: r => (r.s > 0.985 && r.lat > 0.72 * r.hw && r.u > 3.8 && r.u < 7.6 ? LIGHT : r.s < 0.03 && r.u > 5.5 && r.u < 7.5 && r.lat > 0.6 * r.hw ? LIGHT : null),
    extras: k => {
      const z = k.z(0);
      k.box(-0.36, 0.5, z - 0.04, 0.36, 1.02, z + 0.08, dark);
      k.box(-0.38, 0.98, z - 0.05, 0.38, 1.04, z + 0.1, TONES.rim);
      for (let i = 0; i < 13; i++) { const x = -0.31 + i * 0.0517; k.box(x - 0.008, 0.53, z - 0.055, x + 0.008, 0.98, z - 0.03, TONES.rim); }
      k.add(xf(new THREE.ConeGeometry(0.025, 0.09, 8), {p: [0, 1.09, z + 0.03]}), TONES.rim);
      k.both(s => k.box(s * 0.55, 0.32, z - 0.03, s * 0.88, 0.4, z + 0.12, dark));
    },
  },
  {
    id: 'sf90', name: 'Ferrari SF90 Stradale', make: 'Ferrari', model: 'SF90 Stradale',
    L: 4.71, W: 1.972, H: 1.186, wb: 2.65, foh: 1.0, clear: 0.09,
    wf: [0.68, 0.255, 0.508], wr: [0.71, 0.315, 0.508], spokes: 10,
    top: [[0, 0.47], [0.03, 0.56], [0.1, 0.63], [0.25, 0.7], [0.33, 0.74], [0.37, 0.8], [0.47, 1.15], [0.53, 1.186], [0.6, 1.15], [0.7, 1.04], [0.82, 0.99], [0.94, 0.97], [0.985, 0.93], [1, 0.76]],
    belt: [0.64, 0.92], cabin: [0.37, 0.48, 0.59, 0.7], cabinHW: 0.6,
    plan: [[0, 0.74], [0.05, 0.92], [0.18, 1], [0.3, 0.98], [0.48, 0.88], [0.62, 0.93], [0.76, 1], [0.94, 0.96], [1, 0.86]],
    bay: 1, level: 'lower', note: `Parks under the Cullinan: ${under(1.186)} between its roof and the runways.`,
    regions: r => (r.s > 0.6 && r.s < 0.68 && r.u > 3.0 && r.u < 5.4 ? dark : r.s > 0.975 && r.u > 4.6 && r.u < 6.4 && r.lat > 0.45 * r.hw && r.lat < 0.85 * r.hw ? LIGHT : null),
    extras: k => {
      const z = k.z(0.985);
      k.box(-0.7, k.top(0.985) - 0.01, z - 0.06, 0.7, k.top(0.985) + 0.03, z + 0.04);
      k.box(-0.55, 0.12, k.z(0.97), 0.55, 0.3, k.z(1) + 0.01, dark);
    },
  },
  {
    id: 'g63', name: 'Mercedes-AMG G 63', make: 'Mercedes-AMG', model: 'G 63',
    L: 4.66, W: 1.984, H: 1.966, wb: 2.89, foh: 0.8, clear: 0.24,
    wf: [0.8, 0.285, 0.559], wr: [0.8, 0.285, 0.559], spokes: 10, twin: true,
    top: [[0, 1.0], [0.015, 1.09], [0.06, 1.12], [0.24, 1.14], [0.27, 1.16], [0.305, 1.88], [0.33, 1.966], [0.98, 1.966], [0.995, 1.94], [1, 1.86]],
    belt: [1.14, 1.16], cabin: [0.27, 0.32, 0.975, 1.0], sideEnd: 0.97, cabinHW: 0.9, pillars: [0.52, 0.76],
    plan: [[0, 0.93], [0.012, 0.99], [0.03, 1], [0.97, 1], [0.99, 0.99], [1, 0.97]], box: 1,
    bay: 2, level: 'upper', note: 'Boxy and 6\'-5" tall: the lift is the only place it fits over another car.',
    regions: r => (r.s < 0.02 && r.u > 3.8 && r.u < 6.0 && r.lat < 0.5 * r.hw ? dark : r.s > 0.985 && r.u > 3.2 && r.u < 5.6 && r.lat > 0.78 * r.hw ? LIGHT : null),
    extras: k => {
      const c = k.c, zf = k.z(0), zr = k.z(1);
      k.both(s => {
        k.add(xf(new THREE.CylinderGeometry(0.11, 0.11, 0.06, 24).rotateX(Math.PI / 2), {p: [s * 0.66, 0.92, zf - 0.01]}), LIGHT);
        k.box(s * 0.82, k.top(0.1) - 0.01, k.z(0.08), s * 0.94, k.top(0.1) + 0.06, k.z(0.13), LIGHT);
        for (const a of k.axles()) {
          const zc = k.z(a.s), R = a.w[0] / 2;
          for (let i = 0; i < 7; i++) {
            const t0 = Math.PI * i / 7, t1 = Math.PI * (i + 1) / 7, tm = (t0 + t1) / 2, rr = R + 0.1;
            k.add(xf(boxMM(-0.03, -0.035, -rr * (t1 - t0) / 2 - 0.01, 0.03, 0.035, rr * (t1 - t0) / 2 + 0.01), {p: [s * (c.W / 2 + 0.02), R + rr * Math.sin(tm), zc - rr * Math.cos(tm)], r: [tm - Math.PI / 2, 0, 0]}), dark);
          }
        }
        k.add(rod({x: s * (c.W / 2 - 0.05), y: 0.36, z: k.z(0.66)}, {x: s * (c.W / 2 - 0.05), y: 0.36, z: k.z(0.71)}, 0.045, 12), TONES.rim);
        for (const sm of [0.42, 0.62]) k.box(s * (c.W / 2), 1.05, k.z(sm), s * (c.W / 2 + 0.03), 1.08, k.z(sm) + 0.16, TONES.rim);
      });
      for (const y of [0.78, 0.86, 0.94]) k.box(-0.42, y, zf - 0.03, 0.42, y + 0.035, zf + 0.02, TONES.rim);
      const sp = wheelParts(0.8, 0.27, 0.559, 10, true);
      for (const g of [...sp.tire, ...sp.rim]) k.add(xf(g, {p: [0, 1.05, zr + 0.17], r: [0, -Math.PI / 2, 0]}), (sp.tire as THREE.BufferGeometry[]).includes(g) ? TONES.rubber : TONES.rim);
      k.add(xf(new THREE.CylinderGeometry(0.41, 0.41, 0.25, 36).rotateX(Math.PI / 2), {p: [0, 1.05, zr + 0.16]}));
      k.box(-0.5, 0.3, zr - 0.02, 0.5, 0.44, zr + 0.06, dark);
    },
  },
  {
    id: 'revuelto', name: 'Lamborghini Revuelto', make: 'Lamborghini', model: 'Revuelto',
    L: 4.947, W: 2.033, H: 1.16, wb: 2.779, foh: 1.12, clear: 0.1,
    wf: [0.7, 0.265, 0.508], wr: [0.74, 0.355, 0.533], spokes: 6, twin: true,
    top: [[0, 0.48], [0.03, 0.56], [0.15, 0.67], [0.3, 0.78], [0.38, 0.82], [0.49, 1.12], [0.55, 1.16], [0.62, 1.12], [0.72, 1.04], [0.85, 1.0], [0.97, 0.98], [1, 0.82]],
    belt: [0.62, 0.96], cabin: [0.38, 0.5, 0.58, 0.66], cabinHW: 0.58,
    plan: [[0, 0.7], [0.06, 0.92], [0.2, 1], [0.33, 0.98], [0.5, 0.86], [0.64, 0.92], [0.78, 1], [0.96, 0.98], [1, 0.9]], box: 0.2,
    bay: 2, level: 'lower', note: `Parks under the G 63; at ${ftIn(1.16)} it clears the runways by ${under(1.16)}.`,
    regions: r => (r.s > 0.62 && r.s < 0.73 && r.u > 2.5 && r.u < 5.6 ? dark : r.s > 0.97 && r.lat < 0.22 * r.hw && r.u > 3.2 && r.u < 5.4 ? dark : r.s < 0.08 && r.u > 4.6 && r.u < 8 && r.lat > 0.5 * r.hw && r.lat < 0.88 * r.hw ? (Math.abs(r.lat / r.hw - 0.68) < 0.05 || r.u > 7.2 ? LIGHT : null) : null),
    extras: k => {
      const z = k.z(0.95);
      k.box(-0.82, k.top(0.95) + 0.02, z - 0.08, 0.82, k.top(0.95) + 0.05, z + 0.08);
      k.both(s => k.box(s * 0.78, k.top(0.95) - 0.02, z - 0.04, s * 0.8, k.top(0.95) + 0.03, z + 0.04));
      k.add(xf(new THREE.CylinderGeometry(0.1, 0.1, 0.1, 6).rotateX(Math.PI / 2), {p: [0, 0.64, k.z(1) + 0.01]}), dark);
    },
  },
  {
    id: 'db12', name: 'Aston Martin DB12', make: 'Aston Martin', model: 'DB12',
    L: 4.725, W: 1.98, H: 1.295, wb: 2.805, foh: 0.97, clear: 0.12,
    wf: [0.7, 0.275, 0.533], wr: [0.71, 0.315, 0.533], spokes: 10,
    top: [[0, 0.6], [0.03, 0.7], [0.12, 0.77], [0.28, 0.82], [0.43, 0.86], [0.47, 0.89], [0.58, 1.27], [0.64, 1.295], [0.72, 1.24], [0.82, 1.1], [0.9, 1.0], [0.96, 0.97], [1, 0.84]],
    belt: [0.74, 0.9], cabin: [0.47, 0.59, 0.7, 0.86], sideEnd: 0.79, cabinHW: 0.62,
    plan: [[0, 0.76], [0.05, 0.93], [0.18, 1], [0.4, 0.97], [0.58, 0.95], [0.78, 1], [0.95, 0.95], [1, 0.84]], box: 0.05,
    bay: 3, level: 'upper', note: 'Front-engined GT on the lift; its long hood points to the storage wall.',
    regions: r => (r.s < 0.035 && r.lat < 0.46 * r.hw && r.u > 2.2 && r.u < 5.2 ? dark : r.s > 0.235 && r.s < 0.27 && r.u > 4.0 && r.u < 5.0 ? dark : null),
    extras: k => {
      const z = k.z(1);
      k.box(-0.62, k.top(0.995) - 0.02, z - 0.05, 0.62, k.top(0.995) + 0.015, z + 0.03);
      k.both(s => k.add(xf(new THREE.CylinderGeometry(0.045, 0.045, 0.08, 12).rotateX(Math.PI / 2), {p: [s * 0.5, 0.3, z]}), dark));
    },
  },
  {
    id: 'gt3rs', name: 'Porsche 911 GT3 RS', make: 'Porsche', model: '911 GT3 RS',
    L: 4.572, W: 1.9, H: 1.322, wb: 2.457, foh: 0.99, clear: 0.1,
    wf: [0.68, 0.275, 0.508], wr: [0.71, 0.335, 0.533], spokes: 10,
    top: [[0, 0.5], [0.025, 0.6], [0.08, 0.67], [0.2, 0.72], [0.31, 0.78], [0.36, 0.86], [0.44, 1.25], [0.52, 1.322], [0.6, 1.3], [0.7, 1.17], [0.8, 1.03], [0.9, 0.98], [0.97, 0.95], [1, 0.8]],
    belt: [0.7, 0.92], cabin: [0.36, 0.45, 0.6, 0.8], sideEnd: 0.66, cabinHW: 0.64,
    plan: [[0, 0.78], [0.04, 0.92], [0.14, 0.99], [0.25, 1], [0.45, 0.95], [0.62, 0.97], [0.76, 1], [0.92, 0.97], [1, 0.88]], box: 0.1,
    bay: 3, level: 'lower', note: `Parks under the DB12. With its wing it is the tallest of the low cars, ${ftIn(1.322)}: ${under(1.322)} to spare.`,
    regions: r => (r.s > 0.03 && r.s < 0.1 && r.u > 6.2 && r.u < 8.2 && r.lat > 0.6 * r.hw && r.lat < 0.95 * r.hw ? LIGHT : r.s > 0.975 && r.u > 5 && r.u < 6.2 ? LIGHT : null),
    extras: k => {
      // Swan-neck rear wing, front splitter and fender louvres.
      const zw = k.z(0.94), yw = 1.36;
      k.box(-0.82, yw, zw - 0.17, 0.82, yw + 0.04, zw + 0.13);
      k.both(s => {
        k.box(s * 0.8, yw - 0.12, zw - 0.18, s * 0.83, yw + 0.1, zw + 0.16);
        k.box(s * 0.3, k.top(0.9) - 0.02, k.z(0.9), s * 0.33, yw + 0.02, k.z(0.9) + 0.1);
        for (let i = 0; i < 6; i++) { const sz = 0.12 + i * 0.012; k.box(s * 0.52, k.fender(sz) - 0.01, k.z(sz), s * 0.82, k.fender(sz) + 0.02, k.z(sz) + 0.02, dark); }
      });
      k.box(-0.82, 0.08, k.z(0) - 0.03, 0.82, 0.11, k.z(0.04), dark);
    },
  },
  {
    id: 'm750s', name: 'McLaren 750S', make: 'McLaren', model: '750S',
    L: 4.569, W: 1.93, H: 1.196, wb: 2.67, foh: 0.95, clear: 0.1,
    wf: [0.67, 0.245, 0.483], wr: [0.71, 0.305, 0.508], spokes: 10,
    top: [[0, 0.46], [0.03, 0.56], [0.12, 0.66], [0.26, 0.73], [0.34, 0.77], [0.45, 1.15], [0.52, 1.196], [0.59, 1.16], [0.7, 1.04], [0.82, 0.99], [0.95, 0.99], [1, 0.8]],
    belt: [0.62, 0.9], cabin: [0.34, 0.46, 0.59, 0.72], cabinHW: 0.56,
    plan: [[0, 0.72], [0.05, 0.93], [0.2, 1], [0.32, 0.97], [0.5, 0.84], [0.65, 0.9], [0.78, 1], [0.95, 0.96], [1, 0.86]],
    bay: 4, level: 'upper', note: `On the lift in bay 4, its roof ${ftIn(CEIL - LIFT_TOP_RAISED - 1.196)} below the ceiling.`,
    regions: r => (r.s > 0.025 && r.s < 0.09 && r.u > 5.2 && r.u < 7.4 && r.lat > 0.5 * r.hw && r.lat < 0.9 * r.hw ? dark : r.s > 0.6 && r.s < 0.7 && r.u > 3.0 && r.u < 5.4 ? dark : r.s > 0.98 && r.u > 6 && r.u < 6.8 ? LIGHT : null),
    extras: k => {
      const z = k.z(0.97);
      k.box(-0.8, k.top(0.97) + 0.01, z - 0.12, 0.8, k.top(0.97) + 0.035, z + 0.06);
    },
  },
  {
    id: 'chiron', name: 'Bugatti Chiron', make: 'Bugatti', model: 'Chiron',
    L: 4.544, W: 2.038, H: 1.212, wb: 2.711, foh: 0.92, clear: 0.11,
    wf: [0.68, 0.285, 0.508], wr: [0.72, 0.355, 0.533], spokes: 6, twin: true,
    top: [[0, 0.55], [0.03, 0.64], [0.15, 0.74], [0.28, 0.8], [0.33, 0.83], [0.44, 1.17], [0.51, 1.212], [0.58, 1.19], [0.7, 1.08], [0.84, 1.01], [0.95, 1.0], [1, 0.86]],
    belt: [0.7, 0.95], cabin: [0.33, 0.45, 0.58, 0.7], cabinHW: 0.6,
    plan: [[0, 0.8], [0.05, 0.94], [0.2, 1], [0.32, 0.98], [0.48, 0.92], [0.65, 0.95], [0.8, 1], [0.96, 0.97], [1, 0.9]], box: 0.05,
    bay: 4, level: 'lower', note: `Kept on the floor, under the McLaren, with ${under(1.212)} over its roof.`,
    regions: r => (r.s < 0.045 && r.lat < 0.17 * r.hw && r.u > 2.6 && r.u < 6.2 ? dark : r.s > 0.97 && r.u > 6.0 && r.u < 7.0 ? LIGHT : null),
    extras: k => {
      // The C-line, and the spine down the roof.
      const pts = [[0.42, 0.86], [0.5, 0.98], [0.58, 0.96], [0.63, 0.8], [0.635, 0.55], [0.6, 0.34], [0.52, 0.27]];
      k.both(sd => {
        const curve = new THREE.CatmullRomCurve3(pts.map(([s, y]) => new THREE.Vector3(sd * (k.latAt(s, y) + 0.008), y, k.z(s))));
        k.add(new THREE.TubeGeometry(curve, 48, 0.018, 8, false), TONES.rim);
      });
      for (let i = 0; i < 16; i++) { const s = 0.44 + i * 0.02; k.box(-0.012, k.top(s) - 0.01, k.z(s), 0.012, k.top(s) + 0.025, k.z(s) + 0.095); }
      const z = k.z(0) - 0.02;
      k.add(xf(new THREE.TorusGeometry(0.16, 0.022, 8, 24, Math.PI * 1.25), {p: [0, 0.5, z], r: [0, 0, -Math.PI * 0.125]}), TONES.rim);
    },
  },
];

export const carById = (id: string) => CARS.find(c => c.id === id)!;
