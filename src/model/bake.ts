import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';

// In-browser daylight bake: the stand-in for the Cycles lightmaps on the Mesa Townhomes site.
// Every vertex of the static building gathers light over its hemisphere (bake.worker.ts, in a
// pool of workers). Sky light is iterated for three bounces between surfaces (clay albedo 0.7),
// then stored as a ratio to what the same point would see with nothing around it: that ratio
// scales the realtime sky light in the shader (materials.ts), so it carries occlusion, the
// windows, skylights and glass, and the light bounced inside. Sunlight is direct in the realtime
// renderer (shadow map); its bounce is baked here whenever the sun moves, from one shadow ray per
// vertex, then two bounces through the stored hit lists.

const RHO = 0.7;
const S = 32;          // rays per vertex
const OPEN_H = 7 / 9;  // mean CIE-overcast sky over a horizontal, unobstructed hemisphere

type Job = {resolve: (v: any) => void};

export class Bake {
  private workers: Worker[] = [];
  private jobs = new Map<number, Job>();
  private next = 1;
  private meshes: THREE.Mesh[] = [];
  private offsets: number[] = [];
  n = 0;
  private pos!: Float32Array;
  private nrm!: Float32Array;
  private direct!: Float32Array;
  private open!: Float32Array;
  private hits!: Int32Array;
  E!: Float32Array;        // sky radiosity per vertex (direct + interreflected)
  sunField!: Float32Array; // direct sun + bounced sun per vertex
  private alb!: Float32Array; // reflectance per vertex
  ready = false;
  onProgress: (f: number) => void = () => {};

  constructor(private count = Math.max(2, Math.min(8, (navigator.hardwareConcurrency || 4) - 1))) {}

  private call(w: Worker, msg: any, transfer: Transferable[] = []) {
    const id = this.next++;
    return new Promise<any>(resolve => { this.jobs.set(id, {resolve}); w.postMessage({...msg, id}, transfer); });
  }

  /** albedo: reflectance per mesh (default RHO), for the interreflection. */
  async init(meshes: THREE.Mesh[], glass: THREE.Mesh[], albedo: number[] = []) {
    this.meshes = meshes;
    let n = 0;
    for (const m of meshes) { this.offsets.push(n); n += m.geometry.attributes.position.count; }
    this.n = n;
    this.alb = new Float32Array(n).fill(RHO);
    meshes.forEach((m, i) => this.alb.fill(albedo[i] ?? RHO, this.offsets[i], this.offsets[i] + m.geometry.attributes.position.count));
    const strip = (m: THREE.Mesh) => {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', m.geometry.attributes.position.clone());
      g.setAttribute('normal', m.geometry.attributes.normal.clone());
      g.setIndex(m.geometry.index!.clone());
      return g.applyMatrix4(m.matrixWorld);
    };
    const all = mergeGeometries(meshes.map(strip), false)!;
    this.pos = all.attributes.position.array as Float32Array;
    this.nrm = all.attributes.normal.array as Float32Array;
    const idx = all.index!.array as Uint32Array;
    const gl = glass.length ? mergeGeometries(glass.map(strip), false) : null;
    const gpos = gl ? (gl.attributes.position.array as Float32Array) : new Float32Array(0);
    const gidx = gl ? new Uint32Array(gl.index!.array) : new Uint32Array(0);
    const progress = new Map<number, number>();
    const total = n;
    for (let i = 0; i < this.count; i++) {
      const w = new Worker(new URL('./bake.worker.ts', import.meta.url), {type: 'module'});
      w.onmessage = e => {
        const m = e.data;
        if (m.type === 'progress') {
          if (this.ready) return;
          progress.set(m.id, m.done);
          let done = 0; progress.forEach(v => (done += v));
          this.onProgress(Math.min(0.99, done / total));
          return;
        }
        if (m.type === 'ready') { this.readyCount++; this.readyWait?.(); return; }
        const j = this.jobs.get(m.id);
        if (j) { this.jobs.delete(m.id); j.resolve(m); }
      };
      w.postMessage({type: 'init', pos: this.pos, nrm: this.nrm, idx: new Uint32Array(idx), gpos, gidx});
      this.workers.push(w);
    }
    await new Promise<void>(r => { this.readyWait = () => { if (this.readyCount === this.count) r(); }; this.readyWait(); });

    // Sky pass, split into slices across the pool.
    this.direct = new Float32Array(n); this.open = new Float32Array(n); this.hits = new Int32Array(n * S);
    const slices = this.count * 3, step = Math.ceil(n / slices);
    const tasks: Promise<void>[] = [];
    let cursor = 0;
    const runNext = async (w: Worker): Promise<void> => {
      if (cursor >= n) return;
      const start = cursor, end = Math.min(n, cursor + step);
      cursor = end;
      const r = await this.call(w, {type: 'sky', start, end, S});
      this.direct.set(r.direct, start); this.open.set(r.open, start); this.hits.set(r.hits, start * S);
      return runNext(w);
    };
    for (const w of this.workers) tasks.push(runNext(w));
    await Promise.all(tasks);

    // Interreflection: E = direct + rho * mean(E at the hit vertices), three bounces.
    let E = Float32Array.from(this.direct);
    for (let it = 0; it < 3; it++) E = this.gather(E, this.direct);
    this.E = E;
    for (const w of this.workers) w.postMessage({type: 'field', sky: this.field(this.E), sun: new Float32Array(n)});
    this.sunField = new Float32Array(n);
    this.writeAttr('aSky', i => Math.min(1.25, this.E[i] / Math.max(this.open[i], 1e-4)));
    this.writeAttr('aSun', () => 0);
    this.ready = true;
    this.onProgress(1);
  }
  private readyCount = 0;
  private readyWait?: () => void;

  /** Surface radiance over RHO: the worker's probe multiplies by RHO. */
  private field(E: Float32Array) { const out = new Float32Array(E.length); for (let i = 0; i < E.length; i++) out[i] = (this.alb[i] * E[i]) / RHO; return out; }

  private gather(E: Float32Array, base: Float32Array) {
    const n = this.n, out = new Float32Array(n), h = this.hits;
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (let k = 0, o = i * S; k < S; k++) { const v = h[o + k]; if (v >= 0) s += this.alb[v] * E[v]; }
      out[i] = base[i] + s / S;
    }
    return out;
  }

  private writeAttr(name: string, f: (i: number) => number) {
    this.meshes.forEach((m, mi) => {
      const o = this.offsets[mi], c = m.geometry.attributes.position.count;
      let a = m.geometry.getAttribute(name) as THREE.BufferAttribute | undefined;
      if (!a) { a = new THREE.BufferAttribute(new Float32Array(c), 1); m.geometry.setAttribute(name, a); }
      for (let i = 0; i < c; i++) a.setX(i, f(o + i));
      a.needsUpdate = true;
    });
  }

  /** Re-bake the bounced sunlight for a new sun direction (world, toward the sun). */
  async sun(dir: THREE.Vector3) {
    if (!this.ready) return;
    const n = this.n, step = Math.ceil(n / this.count);
    const Esd = new Float32Array(n);
    await Promise.all(this.workers.map(async (w, i) => {
      const start = i * step, end = Math.min(n, start + step);
      if (start >= end) return;
      const r = await this.call(w, {type: 'sun', start, end, dir: dir.toArray()});
      Esd.set(r.out, start);
    }));
    // Two bounces: B1 = rho * mean(Esd at hits), B2 = rho * mean(Esd + B1 at hits).
    const zero = new Float32Array(n);
    let B = this.gather(Esd, zero);
    const tot = new Float32Array(n);
    for (let i = 0; i < n; i++) tot[i] = Esd[i] + B[i];
    B = this.gather(tot, zero);
    this.writeAttr('aSun', i => B[i]);
    for (let i = 0; i < n; i++) tot[i] = Esd[i] + B[i];
    this.sunField = tot;
    for (const w of this.workers) w.postMessage({type: 'field', sky: this.field(this.E), sun: this.field(tot)});
  }

  /** Sky and bounced-sun factors at points on moving parts, with boxes for other moving parts. */
  async probe(points: THREE.Vector3[], boxes: THREE.Box3[]) {
    if (!this.ready || !points.length) return null;
    const p = new Float32Array(points.length * 3);
    points.forEach((v, i) => v.toArray(p, i * 3));
    const b = new Float32Array(boxes.length * 6);
    boxes.forEach((x, i) => { x.min.toArray(b, i * 6); x.max.toArray(b, i * 6 + 3); });
    const r = await this.call(this.workers[0], {type: 'probe', points: p, boxes: b, S: 160});
    return {sky: r.sky as Float32Array, sun: r.sun as Float32Array};
  }

  /** Daylight factor (%) at upward-facing points: sky + internally reflected components. */
  async daylightFactor(points: Float32Array) {
    if (!this.ready) return null;
    const m = points.length / 3, normals = new Float32Array(m * 3);
    for (let i = 0; i < m; i++) normals[i * 3 + 1] = 1;
    const SG = 256, per = Math.ceil(m / this.count);
    const df = new Float32Array(m);
    await Promise.all(this.workers.map(async (w, wi) => {
      const a = wi * per, b = Math.min(m, a + per);
      if (a >= b) return;
      const r = await this.call(w, {type: 'sky', points: points.slice(a * 3, b * 3), normals: normals.slice(a * 3, b * 3), S: SG, start: a + 1e6});
      for (let i = 0; i < b - a; i++) {
        let s = 0;
        for (let k = 0; k < SG; k++) { const v = r.hits[i * SG + k]; if (v >= 0) s += this.alb[v] * this.E[v]; }
        df[a + i] = (100 * (r.direct[i] + s / SG)) / OPEN_H;
      }
    }));
    return df;
  }

  dispose() { this.workers.forEach(w => w.terminate()); }
}
