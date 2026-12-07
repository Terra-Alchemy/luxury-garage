import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {MeshBVH} from 'three-mesh-bvh';
import type {Collider} from './walk.ts';

// The garage's moving parts, run in the viewer. The Blender study tags each moving piece (door leaves,
// lift carriages, ramps, cables, cars and their wheels) and export_web.py writes them out in world space,
// with the rig (hinges, travel, wheel hubs) in aframe.json. Here each piece is hung on a pivot at its
// hinge, and the bays run through the sequences a stacker garage needs, as the old site did: the door
// lifts, the car under the lift backs out, the lift comes down, the car on it drives off down the ramps,
// and back again in the reverse order. The door rams are drawn live, barrel, stage and rod, so they
// follow the leaf. Light: the doors and lifts keep the light baked for them closed and raised; the cars,
// lit per vertex where they park, get a gain as they come out into the sun, and a soft shadow under them
// (they were left out of the bake so the floor carries no shadow of a car that has gone).

type V3 = [number, number, number];
export type RigDoor = {key: string; index: number; x: number; hinge: V3; open_deg: number; lounge: boolean; rams: {a: V3; b: V3; bar: number}[]};
export type RigLift = {key: string; bay: number; x: number; top: number; drop: number; cable: {key: string; y_top: number; y_bot: number}; ramps: {key: string; hinge: V3; deg: number; len: number}[]};
export type RigCar = {id: string; key: string; bay: number; upper: boolean; pos: V3; size: [number, number] | null; front: number; wheels: Record<string, {key: string; hub: V3; r: number}>};
export type RigMeta = {doors: RigDoor[]; lifts: RigLift[]; cars: RigCar[]; door_w: number; door_h: number};

export type CarState = {id: string; name: string; bay: number; upper: boolean; want: boolean; inside: boolean};
export type BayState = {bay: number; status: string | null; busy: boolean; liftDown: boolean; door: boolean | null};
export type GarageState = {cars: CarState[]; bays: BayState[]; lounge: boolean | null; speed: number};

export const CAR_NAMES: Record<string, string> = {
  'gt3-992': 'Porsche 911 GT3 (992)',
  '911-singer': 'Porsche 911 by Singer',
  '930-turbo': 'Porsche 911 Turbo (930)',
  '911-classic': 'Porsche 911 (classic)',
  '911-1964': 'Porsche 911 (1964)',
};
const OUT_NEAR = 6.0;   // m in front of the wall where a car parks on the apron
const OUT_FAR = 11.5;   // ... and the car from under a stacker lift, further out so the one above can follow
const SUN_GAIN = 2.1;   // how much brighter a car reads out in the sun than where it was baked
const OPEN_BAYS = [2, 3, 4];   // bays whose door stands open when the model loads
const ease = (t: number) => t * t * (3 - 2 * t);
const Y = new THREE.Vector3(0, 1, 0);

type Door = {d: RigDoor; pivot: THREE.Object3D; open: number; want: boolean; rams: {a: THREE.Vector3; b0: THREE.Vector3; bar: number; parts: THREE.Mesh[]}[]};
type Ramp = {r: RigLift['ramps'][number]; pivot: THREE.Object3D};
type Lift = {l: RigLift; pivot: THREE.Object3D; cable: THREE.Object3D | null; ramps: Ramp[]; down: number};
type Car = {c: RigCar; pivot: THREE.Object3D; wheels: {pivot: THREE.Object3D; r: number}[]; z: number; want: boolean; inside: boolean;
  gain: {value: number}; shadow: THREE.Mesh | null; outZ: number; axles: [number, number]};
type Bay = {bay: number; door: Door | null; lift: Lift | null; upper: Car | null; lower: Car | null; q: Promise<void>; busy: number; status: string | null};

export class GarageRig {
  private doors: Door[] = [];
  private lifts: Lift[] = [];
  private cars: Car[] = [];
  private bays: Bay[] = [];
  private jobs = new Set<(dt: number) => boolean>();
  private wallZ: number;
  speed = 1;
  private colliderCache: Collider[] | null = null;

  /** gains: the light gain uniform per car id, made when the car materials were prepared; clip: the cut plane. */
  constructor(private root: THREE.Object3D, rig: RigMeta, private changed: () => void, private gains: Map<string, {value: number}>, clip: THREE.Plane[]) {
    const byKey = new Map<string, THREE.Object3D[]>();
    root.traverse(o => {
      const k = o.userData.move as string | undefined;
      if (k && !(o.parent && o.parent.userData.move === k)) { const a = byKey.get(k) ?? []; a.push(o); byKey.set(k, a); }
    });
    const hang = (key: string, at: THREE.Vector3): THREE.Object3D | null => {
      const objs = byKey.get(key);
      if (!objs?.length) return null;
      const pivot = new THREE.Group(); pivot.name = 'pivot ' + key; pivot.position.copy(at); pivot.userData.rigPivot = key;
      const inner = new THREE.Group(); inner.position.copy(at).negate(); pivot.add(inner);
      objs[0].parent!.add(pivot);
      for (const o of objs) inner.add(o);
      return pivot;
    };
    this.wallZ = rig.doors.length ? rig.doors[0].hinge[2] : 0;

    const steel = new THREE.MeshStandardMaterial({color: 0x2a2c2e, metalness: 0.85, roughness: 0.38, clippingPlanes: clip});
    const chrome = new THREE.MeshStandardMaterial({color: 0xd8dadc, metalness: 1, roughness: 0.12, clippingPlanes: clip});
    const unit = new THREE.CylinderGeometry(1, 1, 1, 14, 1);
    for (const d of rig.doors) {
      const pivot = hang(d.key, new THREE.Vector3(...d.hinge));
      if (!pivot) continue;
      const rams = d.rams.map(r => {
        const parts = [steel, steel, chrome, steel].map(m => { const p = new THREE.Mesh(unit, m); p.userData.noCollide = true; root.add(p); return p; });
        return {a: new THREE.Vector3(...r.a), b0: new THREE.Vector3(...r.b), bar: r.bar, parts};
      });
      const door: Door = {d, pivot, open: 0, want: false, rams};
      this.doors.push(door);
    }
    for (const l of rig.lifts) {
      const pivot = hang(l.key, new THREE.Vector3(0, 0, 0));
      if (!pivot) continue;
      const cable = hang(l.cable.key, new THREE.Vector3(0, l.cable.y_top, 0));
      const ramps = l.ramps.map(r => ({r, pivot: hang(r.key, new THREE.Vector3(...r.hinge))})).filter((r): r is Ramp => !!r.pivot);
      this.lifts.push({l, pivot, cable, ramps, down: 0});
    }
    const blob = blobTexture();
    for (const c of rig.cars) {
      const at = new THREE.Vector3(...c.pos);
      const pivot = hang(c.key, at);
      if (!pivot) continue;
      const wheels = Object.values(c.wheels).map(w => {
        const hub = new THREE.Vector3(...w.hub);
        const wp = hang(w.key, hub);
        if (wp) { pivot.children[0].add(wp); } // wheels ride with the body: re-hung inside the car's frame
        return wp ? {pivot: wp, r: w.r} : null;
      }).filter((w): w is {pivot: THREE.Object3D; r: number} => !!w);
      let shadow: THREE.Mesh | null = null;
      if (c.size) {
        const [wx, ly] = c.size;
        shadow = new THREE.Mesh(new THREE.PlaneGeometry(wx * 1.25, ly * 1.12), new THREE.MeshBasicMaterial({map: blob, color: 0x000000, clippingPlanes: clip, transparent: true, opacity: 0.62, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -4}));
        shadow.rotation.x = -Math.PI / 2; shadow.position.y = 0.006; shadow.renderOrder = 1;
        shadow.userData.noCollide = true;
        pivot.add(shadow);
      }
      const hubs = Object.values(c.wheels).map(w => w.hub[2]);
      const axles: [number, number] = hubs.length ? [Math.min(...hubs) - at.z, Math.max(...hubs) - at.z] : [-1.2, 1.2];
      const car: Car = {c, pivot, wheels, z: 0, want: true, inside: true, gain: this.gain(c.id), shadow, outZ: 0, axles};
      this.cars.push(car);
    }
    const bayNos = [...new Set([...this.lifts.map(l => l.l.bay), ...this.cars.map(c => c.c.bay)])].sort((a, b) => a - b);
    for (const n of bayNos) {
      const lift = this.lifts.find(l => l.l.bay === n) ?? null;
      const xs = lift?.l.x ?? this.cars.find(c => c.c.bay === n)?.c.pos[0] ?? 0;
      const door = this.doors.filter(d => !d.d.lounge).sort((a, b) => Math.abs(a.d.x - xs) - Math.abs(b.d.x - xs))[0] ?? null;
      const upper = this.cars.find(c => c.c.bay === n && c.c.upper) ?? null;
      const lower = this.cars.find(c => c.c.bay === n && !c.c.upper) ?? null;
      this.bays.push({bay: n, door, lift, upper, lower, q: Promise.resolve(), busy: 0, status: null});
      if (door && OPEN_BAYS.includes(n)) { door.want = true; door.open = 1; }
    }
    for (const d of this.doors) this.poseDoor(d);
    for (const b of this.bays) for (const c of [b.upper, b.lower]) if (c) {
      c.outZ = this.wallZ + (c === b.lower && b.upper ? OUT_FAR : OUT_NEAR) - c.c.pos[2];
      this.poseCar(c);
    }
    root.updateMatrixWorld(true);
  }

  /** The light gain for a car's materials (one uniform per car, shared by its body and wheels). */
  gain(id: string) {
    let g = this.gains.get(id);
    if (!g) { g = {value: 1}; this.gains.set(id, g); }
    return g;
  }

  // ---------------------------------------------------------------- posing
  private poseDoor(door: Door) {
    const th = THREE.MathUtils.degToRad(door.d.open_deg) * door.open;
    door.pivot.rotation.x = -th;
    const h = door.pivot.position, q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -th);
    for (const r of door.rams) {
      const b = r.b0.clone().sub(h).applyQuaternion(q).add(h);
      const u = b.clone().sub(r.a), lt = u.length(); u.normalize();
      const st = lt - r.bar > 0.3 ? Math.max(0, Math.min(r.bar - 0.1, lt - r.bar - 0.12)) : 0;
      const seg = (m: THREE.Mesh, p0: THREE.Vector3, p1: THREE.Vector3, rad: number) => {
        const len = p0.distanceTo(p1);
        m.visible = len > 1e-3;
        m.position.copy(p0).add(p1).multiplyScalar(0.5);
        m.quaternion.setFromUnitVectors(Y, u);
        m.scale.set(rad, Math.max(len, 1e-3), rad);
      };
      const at = (k: number) => r.a.clone().addScaledVector(u, k);
      seg(r.parts[0], r.a, at(r.bar), 0.035);                                  // barrel
      if (st > 0) { seg(r.parts[1], at(r.bar - 0.06), at(r.bar + st), 0.025); seg(r.parts[2], at(r.bar + st - 0.05), b, 0.014); }
      else { r.parts[1].visible = false; seg(r.parts[2], at(r.bar - 0.06), b, 0.014); }
      seg(r.parts[3], at(-0.05), r.a, 0.022);                                  // base eye
    }
    door.pivot.updateMatrixWorld(true);
  }

  private poseLift(lift: Lift) {
    const d = lift.down * lift.l.drop;
    lift.pivot.position.y = -d;
    if (lift.cable) {
      const {y_top, y_bot} = lift.l.cable;
      lift.cable.scale.y = (y_top - (y_bot - d)) / (y_top - y_bot);
    }
    for (const r of lift.ramps) {
      const h = r.r.hinge[1] - d, beta = THREE.MathUtils.degToRad(r.r.deg);
      const rest = Math.asin(THREE.MathUtils.clamp(h / r.r.len, 0, 1));
      r.pivot.position.y = r.r.hinge[1] - d;
      r.pivot.rotation.x = Math.min(beta, rest) - beta;
    }
    lift.pivot.updateMatrixWorld(true);
    for (const r of lift.ramps) r.pivot.updateMatrixWorld(true);
    lift.cable?.updateMatrixWorld(true);
  }

  /** Floor height under a wheel at world z for the car in bay b: the runways and ramps when its lift is down. */
  private ground(b: Bay, car: Car, z: number) {
    if (!car.c.upper || !b.lift) return 0;
    const lift = b.lift, d = lift.down * lift.l.drop;
    const deck = lift.l.top - d;
    const ramp = lift.ramps[0];
    if (!ramp || lift.down < 0.999) return deck;                 // off the lift only by its ramps, once it is down
    const hz = ramp.r.hinge[2], h = ramp.r.hinge[1] - d;
    const run = Math.sqrt(Math.max(0, ramp.r.len ** 2 - h * h));
    if (z <= hz) return deck;
    if (z >= hz + run) return 0;
    return h * (1 - (z - hz) / run);
  }

  private poseCar(car: Car) {
    const b = this.bays.find(x => x.upper === car || x.lower === car)!;
    const p = car.c.pos, z = p[2] + car.z;
    const [ra, fa] = car.axles;
    const g0 = this.ground(b, car, z + ra), g1 = this.ground(b, car, z + fa);
    const base = car.c.upper && b.lift ? b.lift.l.top : 0;            // the floor it was baked standing on
    const dy = (g0 + g1) / 2 - base;
    car.pivot.position.set(p[0], p[1] + dy, z);
    car.pivot.rotation.x = Math.atan2(g0 - g1, fa - ra);
    const out = THREE.MathUtils.clamp((z - this.wallZ - 0.5) / 3.5, 0, 1);
    car.gain.value = 1 + (SUN_GAIN - 1) * ease(out);
    if (car.shadow) (car.shadow.material as THREE.MeshBasicMaterial).opacity = 0.5 + 0.22 * ease(out);
    car.pivot.updateMatrixWorld(true);
  }

  // ---------------------------------------------------------------- running
  /** Advance the running moves; true while anything moves. */
  update(dt: number) {
    if (!this.jobs.size) return false;
    for (const j of [...this.jobs]) if (j(dt)) this.jobs.delete(j);
    return true;
  }

  private tween(seconds: number, f: (t: number) => void) {
    return new Promise<void>(res => {
      let t = 0;
      const T = Math.max(0.05, seconds / this.speed);
      this.jobs.add(dt => { t = Math.min(1, t + dt / T); f(ease(t)); if (t >= 1) { res(); return true; } return false; });
      this.changed();
    });
  }

  private moveDoor(door: Door | null, to: number) {
    if (!door) return Promise.resolve();
    const from = door.open;
    if (Math.abs(from - to) < 1e-3) return Promise.resolve();
    return this.tween(3.2 * Math.abs(to - from), t => { door.open = from + (to - from) * t; this.poseDoor(door); });
  }

  private moveLift(b: Bay, to: number) {
    const lift = b.lift;
    if (!lift) return Promise.resolve();
    const from = lift.down;
    if (Math.abs(from - to) < 1e-3) return Promise.resolve();
    return this.tween(1.5 + Math.abs(to - from) * lift.l.drop / 0.32, t => {
      lift.down = from + (to - from) * t;
      this.poseLift(lift);
      if (b.upper?.inside) this.poseCar(b.upper);
    });
  }

  private drive(car: Car, to: number) {
    const from = car.z, dist = Math.abs(to - from);
    if (dist < 1e-3) return Promise.resolve();
    let last = from;
    return this.tween(1.6 + dist / 2.2, t => {
      car.z = from + (to - from) * t;
      const dz = car.z - last; last = car.z;
      for (const w of car.wheels) w.pivot.rotation.x += dz / w.r;
      this.poseCar(car);
    });
  }

  private say(b: Bay, s: string | null) { b.status = s; this.changed(); }

  private settled(b: Bay) {
    return (!b.upper || b.upper.want === b.upper.inside) && (!b.lower || b.lower.want === b.lower.inside);
  }

  /** Bring a bay to the cars wanted in it, in the order a stacker garage allows, then its door to where its
   *  switch says. Switches flipped while the door is up are taken in the same opening. */
  private async reconcile(b: Bay) {
    if (!this.settled(b)) {
      if (b.door && b.door.open < 0.999) { this.say(b, 'Opening the door'); await this.moveDoor(b.door, 1); }
      for (let i = 0; i < 4 && !this.settled(b); i++) await this.shuffle(b);
    }
    const d = b.door;
    if (d && Math.abs(d.open - (d.want ? 1 : 0)) > 1e-3) {
      this.say(b, d.want ? 'Opening the door' : 'Closing the door');
      await this.moveDoor(d, d.want ? 1 : 0);
    }
    this.say(b, null);
  }

  private async shuffle(b: Bay) {
    const U = b.upper, L = b.lower;
    const name = (c: Car) => CAR_NAMES[c.c.id] ?? c.c.id;
    if (U && U.want !== U.inside) {
      const needU = U.want, lowerWasIn = !!L?.inside;
      if (L && lowerWasIn) { this.say(b, `${name(L)} backs out`); await this.drive(L, L.outZ); L.inside = false; }
      this.say(b, 'Lowering the lift'); await this.moveLift(b, 1);
      if (needU) { this.say(b, `${name(U)} drives onto the lift`); U.inside = true; await this.drive(U, 0); }
      else { this.say(b, `${name(U)} backs off the lift`); U.inside = false; await this.drive(U, U.outZ); }
      this.say(b, 'Raising the lift'); await this.moveLift(b, 0);
      if (L && lowerWasIn && L.want) { this.say(b, `${name(L)} parks under the lift`); await this.drive(L, 0); L.inside = true; }
    }
    if (L && L.want && !L.inside) {
      if (b.lift && b.lift.down > 1e-3) { this.say(b, 'Raising the lift'); await this.moveLift(b, 0); }
      this.say(b, U ? `${name(L)} parks under the lift` : `${name(L)} drives in`); await this.drive(L, 0); L.inside = true;
    }
    if (L && !L.want && L.inside) { this.say(b, `${name(L)} backs out`); await this.drive(L, L.outZ); L.inside = false; }
  }

  private enqueue(b: Bay, job: () => Promise<void>) {
    b.busy++; this.changed();
    b.q = b.q.then(job).catch(e => console.error(e)).finally(() => { b.busy--; this.changed(); });
  }

  setCar(id: string, on: boolean) {
    const c = this.cars.find(x => x.c.id === id);
    if (!c || c.want === on) return;
    c.want = on;
    const b = this.bays.find(x => x.upper === c || x.lower === c)!;
    this.enqueue(b, () => this.reconcile(b));
  }

  allCars(on: boolean) { for (const c of this.cars) this.setCar(c.c.id, on); }

  /** A bay's door: open, or shut once no car is on its way through it. */
  setDoor(bay: number, open: boolean) {
    const b = this.bays.find(x => x.bay === bay);
    if (!b?.door || b.door.want === open) return;
    b.door.want = open;
    this.changed();
    this.enqueue(b, () => this.reconcile(b));
  }

  allDoors(open: boolean) { for (const b of this.bays) this.setDoor(b.bay, open); this.setLounge(open); }

  /** Every bay: its cars out, then back in. */
  cycle() {
    for (const b of this.bays) {
      this.enqueue(b, async () => {
        const keep = [b.upper?.want, b.lower?.want];
        for (const c of [b.lower, b.upper]) if (c) c.want = false;
        this.changed();
        await this.reconcile(b);
        if (b.upper) b.upper.want = !!keep[0];
        if (b.lower) b.lower.want = !!keep[1];
        this.changed();
        await this.reconcile(b);
      });
    }
  }

  /** The lounge's glass door (the fifth opening): open or shut. */
  setLounge(open: boolean) {
    const d = this.doors.find(x => x.d.lounge);
    if (!d || d.want === open) return;
    d.want = open; this.changed();
    void this.moveDoor(d, open ? 1 : 0);
  }

  get busy() { return this.jobs.size > 0; }

  state(): GarageState {
    const lounge = this.doors.find(x => x.d.lounge);
    return {
      speed: this.speed,
      lounge: lounge ? lounge.want : null,
      cars: this.cars.map(c => ({id: c.c.id, name: CAR_NAMES[c.c.id] ?? c.c.id, bay: c.c.bay, upper: c.c.upper, want: c.want, inside: c.inside})),
      bays: this.bays.map(b => ({bay: b.bay, status: b.status, busy: b.busy > 0, liftDown: !!b.lift && b.lift.down > 0.01, door: b.door ? b.door.want : null})),
    };
  }

  /** Is this object one of the moving parts (or inside one)? */
  static moving(o: THREE.Object3D) {
    for (let p: THREE.Object3D | null = o; p; p = p.parent) if (p.userData.rigPivot || p.userData.move) return true;
    return false;
  }

  /** One collision body per moving piece, in the piece's own frame, for the walker: door leaves, carriages, ramps, cars. */
  colliders(): Collider[] {
    if (this.colliderCache) return this.colliderCache;
    const out: Collider[] = [];
    const pieces: THREE.Object3D[] = [...this.doors.map(d => d.pivot), ...this.lifts.flatMap(l => [l.pivot, ...l.ramps.map(r => r.pivot)]), ...this.cars.map(c => c.pivot)];
    this.root.updateMatrixWorld(true);
    for (const piece of pieces) {
      const inv = piece.matrixWorld.clone().invert();
      const geos: THREE.BufferGeometry[] = [];
      piece.traverse(o => {
        const m = o as THREE.Mesh;
        if (!m.isMesh || m.userData.noCollide) return;
        const mat = m.material as THREE.MeshStandardMaterial;
        if (mat.alphaTest > 0) return;
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', m.geometry.attributes.position.clone());
        g.setIndex(m.geometry.index ? m.geometry.index.clone() : [...Array(m.geometry.attributes.position.count).keys()]);
        g.applyMatrix4(new THREE.Matrix4().multiplyMatrices(inv, m.matrixWorld));
        geos.push(g);
      });
      if (!geos.length) continue;
      const merged = mergeGeometries(geos, false);
      geos.forEach(g => g.dispose());
      out.push({bvh: new MeshBVH(merged), object: piece});
    }
    return this.colliderCache = out;
  }
}

/** A soft oval shadow: dark in the middle, gone at the edge. */
function blobTexture() {
  const n = 128, c = document.createElement('canvas');
  c.width = c.height = n;
  const g = c.getContext('2d')!;
  const grd = g.createRadialGradient(n / 2, n / 2, 0, n / 2, n / 2, n / 2);
  grd.addColorStop(0, 'rgba(255,255,255,1)'); grd.addColorStop(0.55, 'rgba(255,255,255,0.75)'); grd.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = grd; g.fillRect(0, 0, n, n);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.NoColorSpace;
  return t;
}
