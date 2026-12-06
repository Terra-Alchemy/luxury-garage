import * as THREE from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {CSS2DObject, CSS2DRenderer} from 'three/examples/jsm/renderers/CSS2DRenderer.js';
import {GLTFExporter} from 'three/examples/jsm/exporters/GLTFExporter.js';
import {Bake} from './bake.ts';
import {CARS, type CarSpec} from './cars.ts';
import {loadDetailed, rigDetailed, rigProp} from './detailed.ts';
import {GarageBuilder, type PlanItem} from './garage.ts';
import {boxMM} from './geo.ts';
import {
  BAYS, CAR_Z, CLERESTORY, D, DOOR_H, DOOR_PANELS, DOOR_W, DOORS, ENTRY, H, LIFT, LOUNGE, LOUNGE_X, PARAPET, ROOF, SKY_BAY, SKY_LINEAR, TRACK, W, X_E, X_MID, X_W, ftIn,
} from './layout.ts';
import {liftCarriage, liftStatic, poseLift, type LiftRig} from './lifts.ts';
import {clay, glassMat, ledMat, shared, TONES, type ClayMaterial} from './materials.ts';
import {sunPosition} from './sun.ts';
import {FLY_SPEED, Walker} from './walk.ts';

// The garage viewer: the Mesa Townhomes viewer (orbit, views, level cut with stencil poche,
// linework, walk and fly, auto interior exposure) around a model built here instead of loaded:
// the building and lifts are baked for daylight in the browser (bake.ts), the sun is live and
// can be moved, and the cars, lifts and doors run through the sequences a stacked garage needs.

export type Mode = 'orbit' | 'walk' | 'fly';
export type Preset = 'iso' | 'front' | 'inside' | 'top';
export type SunSetting = {lat: number; day: number; hour: number; facing: number};
export type DFStats = {mean: number; min: number; max: number; over2: number; over1: number; points: number};
export type Snapshot = {
  ready: boolean; bake: number; bakeSec: number; verts: number; mode: Mode;
  cars: Record<string, boolean>; inside: Record<string, boolean>; loading: string[];
  bays: {status: string | null; lift: number; busy: boolean; lowerIn: boolean}[];
  sun: {alt: number; az: number}; df: DFStats | null; dfBusy: boolean;
};

const INSIDE_EV = 1.0;          // extra exposure while the camera is inside the garage
const OUT_Z = 9.4;               // where cars wait on the apron
const RISE = LIFT.rise;
const DOOR_Z = -0.03;            // door panel centre line, just inside the wall
const PANEL_H = DOOR_H / DOOR_PANELS;
const SUN_COL = new THREE.Color(0xfff1dc);
const SUN_I = 3.2;

type CarRig = {
  spec: CarSpec; group: THREE.Group; body: THREE.Mesh; wheels: THREE.Object3D[]; mat: ClayMaterial;
  want: boolean; inside: boolean; z: number; axF: number; axR: number; tag: CSS2DObject;
  nodes: THREE.Object3D[];
};
type DoorRig = {group: THREE.Group; panels: THREE.Object3D[]; open: number; mat: ClayMaterial};
type BayRig = {i: number; x: number; lift: LiftRig; liftMat: ClayMaterial; upper?: CarRig; lower?: CarRig; door: DoorRig; q: Promise<void>; status: string | null; busy: number};

/** Meshes under an object, collected first so children can be added to them. */
const meshesIn = (o: THREE.Object3D) => { const out: THREE.Mesh[] = []; o.traverse(x => { if ((x as THREE.Mesh).isMesh) out.push(x as THREE.Mesh); }); return out; };
const ease = (t: number) => t * t * (3 - 2 * t);

/** Door track path at distance s from the floor: (y, z) and the slope. */
function trackPt(s: number, out: THREE.Vector2) {
  const {vertical: hv, radius: r} = TRACK, arc = (r * Math.PI) / 2;
  if (s <= hv) return out.set(s, DOOR_Z);
  if (s <= hv + arc) { const t = (s - hv) / r; return out.set(hv + r * Math.sin(t), DOOR_Z - r * (1 - Math.cos(t))); }
  return out.set(hv + r, DOOR_Z - r - (s - hv - arc));
}

export class GarageEngine {
  private renderer: THREE.WebGLRenderer;
  private labels: CSS2DRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(35, 1, 0.05, 600);
  private controls: OrbitControls;
  private sun = new THREE.DirectionalLight(SUN_COL, SUN_I);
  private hemi = new THREE.HemisphereLight(0xf2f5fb, 0xd8d3c6, 1.7);
  private clip = shared.clip;
  private lines: THREE.LineSegments[] = [];
  private lineMat = new THREE.LineBasicMaterial({color: 0x6f7d69, transparent: true, opacity: 0.5, clippingPlanes: [shared.clip]});
  private stencilBack: THREE.Material;
  private stencilFront: THREE.Material;
  private cap: THREE.Mesh;
  private glass = glassMat();
  private led = ledMat();
  private statics: THREE.Mesh[] = [];
  private colliders: THREE.Box3[] = [];
  plan: PlanItem[] = [];
  private bake = new Bake();
  private bays: BayRig[] = [];
  private cars: CarRig[] = [];
  private loungeDoor!: DoorRig;
  private lounge: {group: THREE.Group; mats: ClayMaterial[]} | null = null;
  private tweens = new Set<(dt: number) => boolean>();
  private walker: Walker;
  private mode: Mode = 'orbit';
  private needs = true;
  private frame = 0;
  private clock = new THREE.Clock();
  private disposed = false;
  private exposure = 1;
  private gain = 1;
  private autoEV = true;
  private bakedOn = true;
  private bakeFade = 0;
  private cutM = 1000;
  private animate = true;
  private speed = 1;
  private sunSet: SunSetting = {lat: 33.4, day: 79, hour: 15, facing: 180};
  private sunInfo = {alt: 0, az: 0};
  private sunTimer = 0;
  private probeTimer = 0;
  private dfOn = false;
  private df: {stats: DFStats; mesh: THREE.Mesh} | null = null;
  private dfBusy = false;
  private dimsOn = false;
  private dims: {line: THREE.LineSegments; tags: CSS2DObject[]} | null = null;
  private tagsOn = false;
  private saved = {pos: new THREE.Vector3(), target: new THREE.Vector3(), fov: 35, near: 0.05};
  private bakeProgress = 0;
  private bakeSec = 0;
  private emitAt = 0;
  private emitDirty = true;
  private ro: ResizeObserver;
  private cleanup: (() => void)[] = [];

  constructor(private host: HTMLElement, private onState: (s: Snapshot) => void, private onMap: (v: {x: number; z: number; fx: number; fz: number}) => void) {
    const r = this.renderer = new THREE.WebGLRenderer({antialias: true, alpha: true, stencil: true});
    r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    r.shadowMap.enabled = true;
    r.shadowMap.type = THREE.PCFShadowMap;
    r.localClippingEnabled = true;
    r.toneMapping = THREE.AgXToneMapping;
    host.prepend(r.domElement);
    this.labels = new CSS2DRenderer();
    Object.assign(this.labels.domElement.style, {position: 'absolute', inset: '0', pointerEvents: 'none'});
    host.append(this.labels.domElement);

    this.controls = new OrbitControls(this.camera, r.domElement);
    this.controls.enableDamping = true;
    this.controls.maxPolarAngle = Math.PI * 0.495;
    this.controls.addEventListener('change', () => this.render());

    // Lights: the sky (hemisphere, scaled per vertex by the bake) and the sun.
    this.scene.add(this.hemi);
    const s = this.sun;
    s.castShadow = true;
    s.shadow.mapSize.set(4096, 4096);
    s.shadow.bias = -0.0003;
    s.shadow.normalBias = 0.025;
    s.shadow.radius = 2;
    Object.assign(s.shadow.camera, {left: -20, right: 20, top: 20, bottom: -20, near: 1, far: 140});
    s.target.position.set(X_MID, 1.5, -D / 2 + 1);
    this.scene.add(s, s.target);

    // Poche, as on the Mesa site: count the solids each pixel's ray enters through the cut, then cap.
    const count = (side: THREE.Side, op: THREE.StencilOp) => new THREE.MeshBasicMaterial({
      side, colorWrite: false, depthWrite: false, depthTest: false, clippingPlanes: [this.clip],
      stencilWrite: true, stencilFunc: THREE.AlwaysStencilFunc, stencilZPass: op, stencilZFail: op, stencilFail: op,
    });
    this.stencilBack = count(THREE.BackSide, THREE.IncrementWrapStencilOp);
    this.stencilFront = count(THREE.FrontSide, THREE.DecrementWrapStencilOp);
    const poche = new THREE.MeshBasicMaterial({
      color: 0x263a33, side: THREE.DoubleSide,
      stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc, stencilZPass: THREE.ZeroStencilOp,
    });
    this.cap = new THREE.Mesh(new THREE.PlaneGeometry(400, 400).rotateX(-Math.PI / 2), poche);
    this.cap.renderOrder = 2; this.cap.frustumCulled = false;
    this.scene.add(this.cap);
    this.scene.onBeforeRender = () => { this.cap.position.y = this.clip.constant; this.cap.visible = this.clip.constant < 100; };

    this.buildStatic();
    this.buildMoving();
    this.walker = new Walker(() => this.walkBoxes());

    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.bindInput();
    this.applySun(true);
    this.view('iso');
    this.loop();
    void this.runBake();
  }

  // ---- model ------------------------------------------------------------------------------------
  private solidify(mesh: THREE.Mesh, edges = 30) {
    for (const m of [this.stencilBack, this.stencilFront]) {
      const st = new THREE.Mesh(mesh.geometry, m);
      st.renderOrder = 1;
      mesh.add(st);
    }
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, edges), this.lineMat);
    mesh.add(e); this.lines.push(e);
  }

  private buildStatic() {
    const b = new GarageBuilder().build();
    for (const x of BAYS) liftStatic(b, x);
    this.colliders = b.colliders;
    this.plan = b.plan;
    const tone = (k: string) => (TONES as Record<string, number>)[k] ?? TONES.clay;
    const mats = new Map<string, THREE.Material>();
    const matFor = (k: string) => {
      let m = mats.get(k);
      if (m) return m;
      if (k === 'glass') m = this.glass;
      else if (k === 'led') m = this.led;
      else if (k === 'leaf') m = clay({color: 0xe9e7df});
      else m = clay({attr: true, color: tone(k), rough: k === 'metal' ? 0.55 : k === 'stone' ? 0.5 : k === 'screen' ? 0.35 : 0.92});
      mats.set(k, m);
      return m;
    };
    for (const mesh of b.parts.meshes(matFor)) {
      const k = mesh.name;
      this.scene.add(mesh);
      mesh.receiveShadow = k !== 'glass' && k !== 'led';
      mesh.castShadow = !['ground', 'glass', 'led'].includes(k);
      if (!['glass', 'led', 'leaf'].includes(k)) this.statics.push(mesh);
      if (k === 'ground') continue;
      if (k === 'glass' || k === 'led') continue;
      if (k === 'leaf') { const e = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, 40), this.lineMat); mesh.add(e); this.lines.push(e); continue; }
      this.solidify(mesh);
    }
    const jg = new THREE.BufferGeometry();
    jg.setAttribute('position', new THREE.Float32BufferAttribute(b.lines, 3));
    const joints = new THREE.LineSegments(jg, this.lineMat);
    this.scene.add(joints); this.lines.push(joints);
  }

  private buildMoving() {
    BAYS.forEach((x, i) => {
      const liftMat = clay({color: TONES.metal, rough: 0.55});
      const lift = liftCarriage(x, liftMat, i);
      lift.y = lift.target = RISE;
      this.scene.add(lift.carriage, ...lift.cables);
      for (const m of meshesIn(lift.carriage)) { m.castShadow = m.receiveShadow = true; this.solidify(m); }
      for (const c of lift.cables) c.castShadow = true;
      poseLift(lift);
      this.bays.push({i, x, lift, liftMat, door: this.buildDoor(x), q: Promise.resolve(), status: null, busy: 0});
    });
    // The fifth bay is a lounge: its door stays shut, and the furniture loads like the cars.
    this.loungeDoor = this.buildDoor(LOUNGE_X);
    void this.loadLounge();
    for (const spec of CARS) {
      const mat = clay({vertexColors: true, color: 0xffffff, rough: 0.55});
      // A stand-in box the size of the car until its model arrives: it is never drawn, but gives
      // the walk, probes and dimensions something to measure.
      const group = new THREE.Group();
      const body = new THREE.Mesh(new THREE.BoxGeometry(spec.W, spec.H, spec.L).translate(0, spec.H / 2, 0), mat);
      body.visible = false;
      body.geometry.computeBoundingBox();
      group.add(body);
      const el = document.createElement('div');
      el.className = 'md-tag';
      el.innerHTML = `<b>${spec.make}</b> ${spec.model}`;
      const tag = new CSS2DObject(el);
      tag.position.set(0, spec.H + 0.25, 0);
      tag.visible = false;
      group.add(tag);
      const bay = this.bays[spec.bay - 1];
      const rig: CarRig = {spec, group, body, wheels: [], mat, want: true, inside: true, z: CAR_Z, axF: -spec.L * 0.3, axR: spec.L * 0.3, tag, nodes: [body]};
      if (spec.level === 'upper') bay.upper = rig; else bay.lower = rig;
      this.cars.push(rig);
      this.scene.add(group);
      this.poseCar(rig);
      void this.loadCar(rig);
    }
  }

  private buildDoor(xb: number): DoorRig {
    const mat = clay({color: TONES.metal, rough: 0.55});
    const group = new THREE.Group();
    group.position.x = xb;
    const panels: THREE.Object3D[] = [];
    const t = 0.045, hw = DOOR_W / 2 - 0.01, hh = PANEL_H / 2 - 0.004, f = 0.065;
    for (let i = 0; i < DOOR_PANELS; i++) {
      const p = new THREE.Group();
      const add = (g: THREE.BufferGeometry, m: THREE.Material) => { const mesh = new THREE.Mesh(g, m); mesh.castShadow = m !== this.glass; mesh.receiveShadow = true; p.add(mesh); return mesh; };
      const frame = [
        boxMM(-hw, -hh, -t / 2, hw, -hh + f, t / 2), boxMM(-hw, hh - f, -t / 2, hw, hh, t / 2),
        boxMM(-hw, -hh + f, -t / 2, -hw + f, hh - f, t / 2), boxMM(hw - f, -hh + f, -t / 2, hw, hh - f, t / 2),
      ];
      for (const u of [-DOOR_W / 6, DOOR_W / 6]) frame.push(boxMM(u - 0.03, -hh + f, -t / 2 + 0.005, u + 0.03, hh - f, t / 2 - 0.005));
      for (const g of frame) this.solidify(add(g, mat));
      add(boxMM(-hw + f, -hh + f, -0.004, hw - f, hh - f, 0.004), this.glass);
      group.add(p);
      panels.push(p);
    }
    const rig = {group, panels, open: 0, mat};
    this.scene.add(group);
    this.poseDoor(rig);
    return rig;
  }

  private poseDoor(d: DoorRig) {
    const a = new THREE.Vector2(), b = new THREE.Vector2();
    const shift = d.open * (DOOR_H + 0.14);
    d.panels.forEach((p, i) => {
      trackPt(shift + i * PANEL_H, a); trackPt(shift + (i + 1) * PANEL_H, b);
      p.position.set(0, (a.x + b.x) / 2, (a.y + b.y) / 2);
      p.rotation.x = Math.atan2(b.y - a.y, b.x - a.x);
    });
  }

  private rampH(z: number) {
    const start = LIFT.rampZ + Math.sqrt(LIFT.rampL ** 2 - LIFT.low ** 2);
    return LIFT.low * THREE.MathUtils.clamp((start - z) / (start - LIFT.rampZ), 0, 1);
  }

  private poseCar(c: CarRig) {
    const bay = this.bays[c.spec.bay - 1];
    let y = 0, pitch = 0;
    if (c.spec.level === 'upper') {
      const hf = this.rampH(c.z + c.axF), hr = this.rampH(c.z + c.axR);
      y = bay.lift.y + (hf + hr) / 2;
      pitch = Math.atan2(hf - hr, c.axR - c.axF);
    }
    c.group.position.set(bay.x, y, c.z);
    c.group.rotation.x = pitch;
  }

  // ---- daylight bake ------------------------------------------------------------------------------
  private async runBake() {
    const t0 = performance.now();
    this.bake.onProgress = f => { this.bakeProgress = f; this.emit(); };
    const proxy: THREE.Mesh[] = DOORS.map(x => new THREE.Mesh(boxMM(x - DOOR_W / 2, 0, 0.12, x + DOOR_W / 2, DOOR_H, 0.14)));
    proxy.forEach(m => m.updateMatrixWorld());
    const glass = [...this.scene.children.filter(o => (o as THREE.Mesh).isMesh && o.name === 'glass') as THREE.Mesh[], ...proxy];
    this.statics.forEach(m => m.updateMatrixWorld());
    // Reflectance: white clay 0.7, but the concrete slab 0.4 and the paving and ground outside 0.3 and 0.2.
    const ALB: Record<string, number> = {floor: 0.4, apron: 0.3, ground: 0.2, rubber: 0.25, screen: 0.3};
    await this.bake.init(this.statics, glass, this.statics.map(m => ALB[m.name] ?? 0.7));
    if (this.disposed) return;
    this.bakeSec = (performance.now() - t0) / 1000;
    console.info(`Daylight bake: ${this.bake.n} vertices in ${this.bakeSec.toFixed(1)} s`);
    this.bakeFade = 0.0001;
    await this.bake.sun(this.sun.position.clone().sub(this.sun.target.position).normalize());
    await this.probe();
    if (this.dfOn) void this.computeDF();
    this.emit(true);
  }

  private dynBoxes(skip?: THREE.Object3D) {
    const out: {box: THREE.Box3; owner: THREE.Object3D}[] = [];
    for (const c of this.cars) {
      if (!c.group.visible) continue;
      c.group.updateMatrixWorld();
      out.push({box: c.body.geometry.boundingBox!.clone().applyMatrix4(c.body.matrixWorld), owner: c.group});
    }
    for (const b of this.bays) {
      const y = b.lift.y + LIFT.low;
      for (const s of [-1, 1]) {
        const x = b.x + s * LIFT.runC;
        out.push({box: new THREE.Box3(new THREE.Vector3(x - LIFT.runW / 2, y - LIFT.runT, LIFT.runZ1), new THREE.Vector3(x + LIFT.runW / 2, y + 0.02, LIFT.runZ0)), owner: b.lift.carriage});
      }
      for (const z of [LIFT.zF, LIFT.zR])
        out.push({box: new THREE.Box3(new THREE.Vector3(b.x - LIFT.postX - 0.12, b.lift.y, z - LIFT.beamD / 2), new THREE.Vector3(b.x + LIFT.postX + 0.12, b.lift.y + 0.31, z + LIFT.beamD / 2)), owner: b.lift.carriage});
      const v = new THREE.Vector2();
      trackPt(b.door.open * (DOOR_H + 0.14), v);
      if (v.x < DOOR_H - 0.05) out.push({box: new THREE.Box3(new THREE.Vector3(b.x - DOOR_W / 2, v.x, -0.08), new THREE.Vector3(b.x + DOOR_W / 2, DOOR_H, 0.02)), owner: b.door.group});
    }
    return skip ? out.filter(o => o.owner !== skip) : out;
  }

  private walkBoxes() { return [...this.colliders, ...this.dynBoxes().map(o => o.box)]; }

  /** One sky and sun-bounce value for each moving object, measured round it. */
  private async probe() {
    if (!this.bake.ready) return;
    const jobs: {mat: ClayMaterial; pts: THREE.Vector3[]; boxes: THREE.Box3[]}[] = [];
    for (const c of this.cars) {
      if (!c.group.visible) continue;
      c.group.updateMatrixWorld();
      const bb = c.body.geometry.boundingBox!.clone().applyMatrix4(c.body.matrixWorld), m = bb.getCenter(new THREE.Vector3());
      const pts = [new THREE.Vector3(m.x, bb.max.y + 0.06, m.z), new THREE.Vector3(bb.min.x - 0.06, m.y, m.z), new THREE.Vector3(bb.max.x + 0.06, m.y, m.z),
        new THREE.Vector3(m.x, m.y, bb.min.z - 0.06), new THREE.Vector3(m.x, m.y, bb.max.z + 0.06)];
      jobs.push({mat: c.mat, pts, boxes: this.dynBoxes(c.group).map(o => o.box)});
    }
    for (const b of this.bays) {
      const y = b.lift.y + LIFT.low;
      jobs.push({mat: b.liftMat, pts: [-1, 1].flatMap(s => [new THREE.Vector3(b.x + s * (LIFT.runC + LIFT.runW / 2 + 0.05), y - 0.05, -2.5), new THREE.Vector3(b.x + s * (LIFT.runC + LIFT.runW / 2 + 0.05), y - 0.05, -6)]),
        boxes: this.dynBoxes(b.lift.carriage).map(o => o.box)});
      const dy = 1.4 + b.door.open * 2.6;
      jobs.push({mat: b.door.mat, pts: [new THREE.Vector3(b.x, dy, -0.35), new THREE.Vector3(b.x - 3, dy, -0.35), new THREE.Vector3(b.x + 3, dy, -0.35)], boxes: []});
    }
    if (this.lounge) {
      const bb = new THREE.Box3().setFromObject(this.lounge.group), m = bb.getCenter(new THREE.Vector3());
      const pts = [new THREE.Vector3(m.x, bb.max.y + 0.1, m.z), new THREE.Vector3(bb.max.x + 0.1, 0.5, m.z), new THREE.Vector3(m.x, 0.5, bb.max.z + 0.1), new THREE.Vector3(m.x, 0.5, bb.min.z - 0.1)];
      for (const mat of this.lounge.mats) jobs.push({mat, pts, boxes: this.dynBoxes().map(o => o.box)});
    }
    if (this.loungeDoor) jobs.push({mat: this.loungeDoor.mat, pts: [-3, 0, 3].map(dx => new THREE.Vector3(LOUNGE_X + dx, 1.4, -0.35)), boxes: []});
    const res = await Promise.all(jobs.map(j => this.bake.probe(j.pts, j.boxes)));
    if (this.disposed) return;
    res.forEach((r, i) => {
      if (!r) return;
      const j = jobs[i];
      let sky = 0, sun = 0;
      for (let q = 0; q < r.sky.length; q++) { sky += r.sky[q]; sun += r.sun[q]; }
      j.mat.userData.sky.value = Math.min(1.1, sky / r.sky.length);
      j.mat.userData.sun.value = sun / r.sun.length;
    });
    this.render();
  }

  private queueProbe() {
    clearTimeout(this.probeTimer);
    this.probeTimer = window.setTimeout(() => void this.probe(), 120);
  }

  // ---- sun --------------------------------------------------------------------------------------
  setSun(s: Partial<SunSetting>) { this.sunSet = {...this.sunSet, ...s}; this.applySun(false); }

  private applySun(first: boolean) {
    const {lat, day, hour, facing} = this.sunSet;
    const p = sunPosition(lat, day, hour, facing);
    this.sunInfo = {alt: p.alt, az: p.az};
    const up = p.alt > 0.5;
    const t = this.sun.target.position;
    this.sun.position.copy(t).addScaledVector(p.dir, 70);
    // Low sun is warmer and weaker; below the horizon it is off, leaving the sky.
    const k = up ? THREE.MathUtils.smoothstep(p.alt, 0.5, 14) : 0;
    this.sun.intensity = SUN_I * k;
    this.sun.color.copy(SUN_COL).lerp(new THREE.Color(0xffc48a), 1 - THREE.MathUtils.smoothstep(p.alt, 4, 30));
    shared.uSunCol.value.copy(this.sun.color).multiplyScalar(this.sun.intensity);
    this.hemi.intensity = 1.7 * (0.35 + 0.65 * THREE.MathUtils.smoothstep(p.alt, -6, 20));
    this.render(); this.emit();
    if (first) return;
    clearTimeout(this.sunTimer);
    this.sunTimer = window.setTimeout(async () => {
      if (!this.bake.ready) return;
      await this.bake.sun(p.dir);
      await this.probe();
      this.render();
    }, 140);
  }

  // ---- daylight factor --------------------------------------------------------------------------
  setDF(on: boolean) {
    this.dfOn = on;
    if (this.df) this.df.mesh.visible = on;
    if (on && !this.df && this.bake.ready) void this.computeDF();
    this.render(); this.emit(true);
  }

  private async computeDF() {
    if (this.dfBusy) return;
    this.dfBusy = true; this.emit(true);
    const step = 0.4, x0 = X_W + 0.3, x1 = X_E - 0.3, z0 = -D + 0.75, z1 = -0.3, y = 0.85;
    const nx = Math.round((x1 - x0) / step) + 1, nz = Math.round((z1 - z0) / step) + 1;
    const pts = new Float32Array(nx * nz * 3);
    for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) pts.set([x0 + ((x1 - x0) * i) / (nx - 1), y, z0 + ((z1 - z0) * j) / (nz - 1)], (j * nx + i) * 3);
    const df = await this.bake.daylightFactor(pts);
    this.dfBusy = false;
    if (!df || this.disposed) return;
    const cv = document.createElement('canvas');
    cv.width = nx; cv.height = nz;
    const ctx = cv.getContext('2d')!, img = ctx.createImageData(nx, nz);
    let sum = 0, mn = Infinity, mx = 0, o2 = 0, o1 = 0;
    for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) {
      const v = df[j * nx + i];
      sum += v; mn = Math.min(mn, v); mx = Math.max(mx, v); if (v >= 2) o2++; if (v >= 1) o1++;
      const [r, g, b] = dfColor(v);
      img.data.set([r, g, b, 175], (j * nx + i) * 4);
    }
    ctx.putImageData(img, 0, 0);
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.magFilter = THREE.LinearFilter; tex.minFilter = THREE.LinearFilter;
    const mat = new THREE.MeshBasicMaterial({map: tex, transparent: true, depthWrite: false, toneMapped: false, clippingPlanes: [this.clip], polygonOffset: true, polygonOffsetFactor: -2});
    const w = x1 - x0 + step, d = z1 - z0 + step;
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, d).rotateX(-Math.PI / 2), mat);
    mesh.position.set((x0 + x1) / 2, 0.012, (z0 + z1) / 2);
    mesh.renderOrder = 3;
    mesh.visible = this.dfOn;
    this.scene.add(mesh);
    const n = nx * nz;
    this.df = {mesh, stats: {mean: sum / n, min: mn, max: mx, over2: o2 / n, over1: o1 / n, points: n}};
    this.render(); this.emit(true);
  }

  // ---- sequences ----------------------------------------------------------------------------------
  private run(step: (dt: number) => boolean) {
    return new Promise<void>(res => { this.tweens.add(dt => { const done = step(dt); if (done) res(); return done; }); });
  }

  private tween(seconds: number, f: (t: number) => void) {
    let t = 0;
    const T = Math.max(0.05, seconds / this.speed);
    return this.run(dt => { t = Math.min(1, t + dt / T); f(ease(t)); return t >= 1; });
  }

  private moveDoor(b: BayRig, to: number) {
    const from = b.door.open;
    if (Math.abs(from - to) < 1e-3) return Promise.resolve();
    return this.tween(2.6 * Math.abs(to - from), t => { b.door.open = from + (to - from) * t; this.poseDoor(b.door); });
  }

  private moveLift(b: BayRig, to: number) {
    const from = b.lift.y;
    if (Math.abs(from - to) < 1e-3) return Promise.resolve();
    return this.tween(1.2 + Math.abs(to - from) / 0.32, t => {
      b.lift.y = from + (to - from) * t;
      poseLift(b.lift);
      if (b.upper && b.upper.inside) this.poseCar(b.upper);
      this.updateDims();
    });
  }

  private drive(c: CarRig, to: number) {
    const from = c.z, dist = Math.abs(to - from);
    if (dist < 1e-3) return Promise.resolve();
    let last = from;
    return this.tween(1.4 + dist / 2.4, t => {
      c.z = from + (to - from) * t;
      const dz = c.z - last; last = c.z;
      for (const w of c.wheels) w.rotation.x += dz / (w.userData.radius as number);
      this.poseCar(c);
      this.updateDims();
    });
  }

  private place(c: CarRig, inside: boolean) {
    c.inside = inside;
    c.z = inside ? CAR_Z : OUT_Z;
    this.poseCar(c);
    this.show(c, inside);
  }

  private show(c: CarRig, on: boolean) { c.group.visible = on; c.tag.visible = this.tagsOn && on; }

  private say(b: BayRig, s: string | null) { b.status = s; this.emit(true); }

  /** Bring a bay to the cars wanted in it, in the order a stacker garage allows. */
  private async reconcile(b: BayRig) {
    const U = b.upper, L = b.lower;
    const needU = !!U?.want, needL = !!L?.want;
    if (needU === !!U?.inside && needL === !!L?.inside) return;
    if (!this.animate) {
      if (U) this.place(U, needU);
      if (L) this.place(L, needL);
      b.lift.y = needU || needL ? RISE : b.lift.y;
      poseLift(b.lift);
      if (U) this.poseCar(U);
      this.updateDims(); this.queueProbe(); this.render();
      return;
    }
    const name = (c: CarRig) => c.spec.name;
    this.say(b, 'Opening door');
    await this.moveDoor(b, 1);
    if (U && needU !== U.inside) {
      const lowerWasIn = !!L?.inside;
      if (L && lowerWasIn) { this.say(b, `${name(L)} backs out`); await this.drive(L, OUT_Z); L.inside = false; this.show(L, false); }
      this.say(b, 'Lowering lift'); await this.moveLift(b, 0);
      if (needU) {
        U.z = OUT_Z; this.show(U, true); this.poseCar(U);
        this.say(b, `${name(U)} drives onto the lift`); await this.drive(U, CAR_Z); U.inside = true;
      } else {
        this.say(b, `${name(U)} backs off the lift`); await this.drive(U, OUT_Z); U.inside = false; this.show(U, false);
      }
      this.say(b, 'Raising lift'); await this.moveLift(b, RISE);
      if (L && lowerWasIn && L.want) { L.z = OUT_Z; this.show(L, true); this.poseCar(L); this.say(b, `${name(L)} parks under the lift`); await this.drive(L, CAR_Z); L.inside = true; }
    }
    if (L && L.want && !L.inside) {
      if (b.lift.y < RISE - 1e-3) { this.say(b, 'Raising lift'); await this.moveLift(b, RISE); }
      L.z = OUT_Z; this.show(L, true); this.poseCar(L);
      this.say(b, `${name(L)} parks under the lift`); await this.drive(L, CAR_Z); L.inside = true;
    }
    if (L && !L.want && L.inside) { this.say(b, `${name(L)} backs out`); await this.drive(L, OUT_Z); L.inside = false; this.show(L, false); }
    this.say(b, 'Closing door'); await this.moveDoor(b, 0);
    this.say(b, null);
    this.queueProbe();
  }

  private enqueue(b: BayRig, job: () => Promise<void>) {
    b.busy++; this.emit(true);
    b.q = b.q.then(job).catch(e => console.error(e)).finally(() => { b.busy--; this.emit(true); });
  }

  setCar(id: string, on: boolean) {
    const c = this.cars.find(x => x.spec.id === id);
    if (!c || c.want === on) return;
    c.want = on;
    const b = this.bays[c.spec.bay - 1];
    this.enqueue(b, () => this.reconcile(b));
  }

  allCars(on: boolean) { for (const c of this.cars) this.setCar(c.spec.id, on); }

  liftTo(bay: number, up: boolean) {
    const b = this.bays[bay];
    this.enqueue(b, async () => {
      if (!up && b.lower?.inside) return; // the car parked underneath has to leave first
      if (!this.animate) { b.lift.y = up ? RISE : 0; poseLift(b.lift); if (b.upper?.inside) this.poseCar(b.upper); this.updateDims(); this.render(); }
      else { this.say(b, up ? 'Raising lift' : 'Lowering lift'); await this.moveLift(b, up ? RISE : 0); this.say(b, null); }
      this.queueProbe();
    });
  }

  allLifts(up: boolean) { this.bays.forEach((b, i) => { if (up || !b.lower?.inside) this.liftTo(i, up); }); }

  /** Run every bay through a full cycle: its cars out, then back in. */
  demo() {
    for (const b of this.bays) {
      this.enqueue(b, async () => {
        const keep = [b.upper?.want, b.lower?.want];
        for (const c of [b.lower, b.upper]) if (c) c.want = false;
        this.emit(true);
        await this.reconcile(b);
        if (b.upper) b.upper.want = !!keep[0];
        if (b.lower) b.lower.want = !!keep[1];
        this.emit(true);
        await this.reconcile(b);
      });
    }
  }

  setAnimate(on: boolean) { this.animate = on; }
  setSpeed(x: number) { this.speed = x; }

  private loading = new Set<string>();

  /** The lounge set in the fifth bay (blender/prep_lounge.py): Wells sectional, rug, coffee table. */
  private async loadLounge() {
    try {
      const leather = clay({vertexColors: true, color: 0xffffff, rough: 0.5});
      const matte = clay({vertexColors: true, color: 0xffffff, rough: 0.9});
      const group = rigProp(await loadDetailed('furniture/wells-lounge.glb'), leather, matte);
      if (this.disposed) return;
      group.position.set(LOUNGE.x, 0, LOUNGE.z);
      this.scene.add(group);
      this.lounge = {group, mats: [leather, matte]};
      this.queueProbe(); this.render();
    } catch (e) {
      console.warn('Could not load the lounge furniture', e);
    }
  }

  /** Swap a car's stand-in for its detailed model once the GLB has loaded. */
  private async loadCar(c: CarRig) {
    this.loading.add(c.spec.id); this.emit(true);
    try {
      const parts = rigDetailed(await loadDetailed(c.spec.file), c.mat);
      if (this.disposed) return;
      for (const o of c.nodes) c.group.remove(o);
      c.nodes = [parts.root]; c.body = parts.body; c.wheels = parts.wheels;
      c.group.add(parts.root);
      const zs = c.wheels.map(w => w.position.z);
      if (zs.length) { c.axF = Math.min(...zs); c.axR = Math.max(...zs); }
      c.tag.position.y = c.body.geometry.boundingBox!.max.y + 0.25;
      this.poseCar(c);
      this.queueProbe(); this.updateDims(); this.render();
    } catch (e) {
      console.warn(`Could not load ${c.spec.file}`, e);
    } finally {
      this.loading.delete(c.spec.id); this.emit(true);
    }
  }

  setTags(on: boolean) { this.tagsOn = on; for (const c of this.cars) c.tag.visible = on && c.group.visible; this.render(); }

  setDims(on: boolean) { this.dimsOn = on; this.updateDims(); this.render(); }

  /** Vertical dimension strings at the front of each lift: clear height under it and above the cars. */
  private updateDims() {
    if (!this.dimsOn) { if (this.dims) { this.dims.line.visible = false; this.dims.tags.forEach(t => (t.visible = false)); } return; }
    if (!this.dims) {
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(4 * 8 * 6), 3));
      const line = new THREE.LineSegments(g, new THREE.LineBasicMaterial({color: 0x234d3e, depthTest: false, transparent: true}));
      line.renderOrder = 5; line.frustumCulled = false;
      const tags = Array.from({length: 16}, () => { const el = document.createElement('div'); el.className = 'md-dim'; const o = new CSS2DObject(el); this.scene.add(o); return o; });
      this.scene.add(line);
      this.dims = {line, tags};
    }
    const pos = this.dims.line.geometry.attributes.position as THREE.BufferAttribute;
    let v = 0, t = 0;
    const seg = (x: number, y0: number, y1: number, z: number) => {
      pos.setXYZ(v++, x, y0, z); pos.setXYZ(v++, x, y1, z);
      for (const y of [y0, y1]) { pos.setXYZ(v++, x - 0.1, y, z); pos.setXYZ(v++, x + 0.1, y, z); }
    };
    const label = (x: number, y: number, z: number, text: string) => {
      const o = this.dims!.tags[t++]; o.position.set(x, y, z); (o.element as HTMLElement).textContent = text; o.visible = true;
    };
    for (const b of this.bays) {
      const x = b.x, z = LIFT.zF + 0.45;
      const under = b.lift.y;
      seg(x, 0, under, z);
      label(x, under / 2, z, `${ftIn(under)} clear`);
      if (b.upper?.inside && b.upper.group.visible) {
        const roof = b.lift.y + LIFT.low + b.upper.spec.H;
        seg(x, roof, H, z);
        label(x, (roof + H) / 2, z, `${ftIn(H - roof)} to ceiling`);
      }
    }
    for (; v < pos.count; v++) pos.setXYZ(v, 0, -50, 0);
    for (; t < this.dims.tags.length; t++) this.dims.tags[t].visible = false;
    pos.needsUpdate = true;
    this.dims.line.visible = true;
    this.render();
  }

  // ---- view -----------------------------------------------------------------------------------------
  render() { this.needs = true; }

  private resize() {
    const w = this.host.clientWidth, h = this.host.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.labels.setSize(w, h);
    this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); this.render();
  }

  private insideGarage(p: THREE.Vector3) { return p.x > X_W && p.x < X_E && p.z > -D && p.z < 0 && p.y > -0.2 && p.y < H; }

  private loop = () => {
    this.frame = requestAnimationFrame(this.loop);
    const dt = Math.min(this.clock.getDelta(), 0.1);
    if (this.tweens.size) { for (const f of [...this.tweens]) if (f(dt)) this.tweens.delete(f); this.needs = true; this.emit(); }
    if (this.bakeFade > 0 && this.bakeFade < 1) { this.bakeFade = Math.min(1, this.bakeFade + dt / 0.8); this.needs = true; }
    shared.uBake.value = this.bakedOn ? this.bakeFade : 0;
    const want = this.autoEV && this.bakedOn && this.insideGarage(this.camera.position) ? 2 ** INSIDE_EV : 1;
    if (this.gain !== want) {
      this.gain += (want - this.gain) * Math.min(1, dt * 6);
      if (Math.abs(this.gain - want) < 2e-3) this.gain = want;
      this.needs = true;
    }
    this.renderer.toneMappingExposure = 1.5 * this.exposure * this.gain;
    let moving = false;
    if (this.mode !== 'orbit') { moving = this.walker.moving(); this.walker.update(dt, this.camera); }
    else moving = this.controls.update();
    if (this.needs || moving) {
      this.renderer.render(this.scene, this.camera);
      this.labels.render(this.scene, this.camera);
      this.needs = false;
      const f = this.camera.getWorldDirection(new THREE.Vector3());
      if (Math.hypot(f.x, f.z) < 0.2) f.set(0, 1, 0).applyQuaternion(this.camera.quaternion);
      this.onMap({x: this.camera.position.x, z: this.camera.position.z, fx: f.x, fz: f.z});
    }
    if (this.emitDirty && performance.now() - this.emitAt > 90) this.emit(true);
  };

  view(p: Preset) {
    this.setMode('orbit');
    const target = new THREE.Vector3(X_MID, 1.6, -D / 2), c = this.camera, ctl = this.controls;
    if (p === 'inside') {
      target.set(-0.6, 0.9, -8.6);
      c.position.set(0.15, 3.95, -0.45);
    } else {
      const dir = {iso: new THREE.Vector3(-0.62, 0.78, 1), front: new THREE.Vector3(0, 0.14, 1), top: new THREE.Vector3(0, 1, 0.001)}[p].normalize();
      const r = {iso: 36, front: 36, top: 42}[p];
      target.set(p === 'iso' ? X_MID - 3.5 : X_MID, p === 'top' ? 0 : p === 'iso' ? 0.6 : 2.2, p === 'iso' ? -D / 2 + 0.6 : -D / 2);
      c.position.copy(target).addScaledVector(dir, r);
    }
    c.fov = p === 'inside' ? 58 : 35; c.updateProjectionMatrix();
    ctl.target.copy(target); ctl.update(); this.render();
  }

  setMode(m: Mode) {
    if (m === this.mode) return;
    const c = this.camera, w = this.walker;
    if (this.mode === 'orbit') {
      this.saved.pos.copy(c.position); this.saved.target.copy(this.controls.target);
      this.saved.fov = c.fov; this.saved.near = c.near;
      this.controls.enabled = false;
      c.fov = 70; c.near = 0.03; c.updateProjectionMatrix();
    }
    if (m === 'orbit') {
      w.clearKeys();
      c.fov = this.saved.fov; c.near = this.saved.near; c.updateProjectionMatrix();
      c.position.copy(this.saved.pos); this.controls.target.copy(this.saved.target);
      this.controls.enabled = true; this.controls.update();
      this.clip.constant = this.cutM;
    } else {
      if (m === 'walk' && this.mode === 'orbit') w.place(-6.2, 0.02, -8.75, Math.atan2(-1, -0.35));
      else if (this.mode === 'orbit') w.fromCamera(c);
      w.setFlying(m === 'fly');
      this.clip.constant = m === 'walk' ? 1000 : this.cutM;
    }
    this.mode = m; this.render(); this.emit(true);
  }

  setCut(m: number | null) { this.cutM = m ?? 1000; if (this.mode !== 'walk') { this.clip.constant = this.cutM; this.render(); } }
  setEdges(on: boolean) { this.lines.forEach(l => (l.visible = on)); this.render(); }
  setBaked(on: boolean) { this.bakedOn = on; this.render(); }
  setExposure(ev: number) { this.exposure = 2 ** ev; this.render(); }
  setAutoEV(on: boolean) { this.autoEV = on; this.render(); }
  setFlySpeed(v: number) { this.walker.flySpeed = v; }
  static readonly FLY = FLY_SPEED;

  private bindInput() {
    const canvas = this.renderer.domElement;
    const onKey = (e: KeyboardEvent) => {
      if (this.mode === 'orbit') return;
      if (e.target instanceof HTMLInputElement) return;
      if (e.type === 'keydown' && e.code === 'KeyF' && !e.repeat) { this.setMode(this.mode === 'walk' ? 'fly' : 'walk'); return; }
      if (e.type === 'keydown' && e.code === 'Escape') { this.setMode('orbit'); return; }
      this.walker.key(e.code, e.type === 'keydown');
      if (e.code.startsWith('Arrow') || e.code === 'Space') e.preventDefault();
    };
    let dragging = false;
    const onDown = (e: PointerEvent) => { if (this.mode === 'orbit' || e.button !== 0) return; dragging = true; canvas.classList.add('looking'); };
    const onUp = () => { dragging = false; canvas.classList.remove('looking'); };
    const onMouse = (e: MouseEvent) => { if (this.mode !== 'orbit' && dragging) { this.walker.look(e.movementX, e.movementY); this.render(); } };
    const onBlur = () => { this.walker.clearKeys(); onUp(); };
    window.addEventListener('keydown', onKey); window.addEventListener('keyup', onKey);
    canvas.addEventListener('pointerdown', onDown); window.addEventListener('pointerup', onUp);
    document.addEventListener('mousemove', onMouse); window.addEventListener('blur', onBlur);
    this.cleanup.push(() => {
      window.removeEventListener('keydown', onKey); window.removeEventListener('keyup', onKey);
      canvas.removeEventListener('pointerdown', onDown); window.removeEventListener('pointerup', onUp);
      document.removeEventListener('mousemove', onMouse); window.removeEventListener('blur', onBlur);
    });
  }

  private emit(force = false) {
    this.emitDirty = true;
    if (!force && performance.now() - this.emitAt < 90) return;
    this.emitAt = performance.now(); this.emitDirty = false;
    const cars: Record<string, boolean> = {}, inside: Record<string, boolean> = {};
    for (const c of this.cars) { cars[c.spec.id] = c.want; inside[c.spec.id] = c.inside; }
    this.onState({
      ready: this.bake.ready, bake: this.bakeProgress, bakeSec: this.bakeSec, verts: this.bake.n, mode: this.mode, cars, inside, loading: [...this.loading],
      bays: this.bays.map(b => ({status: b.status, lift: b.lift.y, busy: b.busy > 0, lowerIn: !!b.lower?.inside})),
      sun: this.sunInfo, df: this.df?.stats ?? null, dfBusy: this.dfBusy,
    });
  }

  /** The model as it stands (cars, lift and door positions) as a GLB, for Blender. */
  async exportGLB() {
    const out = new THREE.Scene();
    const mats = new Map<THREE.Material, THREE.Material>();
    const plain = (m: THREE.Material) => {
      let p = mats.get(m);
      if (p) return p;
      const src = m as THREE.MeshStandardMaterial;
      if (m === this.glass) p = new THREE.MeshStandardMaterial({name: 'Glass', color: TONES.glass, transparent: true, opacity: 0.35, roughness: 0.05});
      else if (m === this.led) p = new THREE.MeshStandardMaterial({name: 'LED', color: TONES.led, emissive: TONES.led, emissiveIntensity: 2});
      else p = new THREE.MeshStandardMaterial({name: src.vertexColors ? 'CarClay' : 'Clay', color: src.color, vertexColors: src.vertexColors, roughness: src.roughness});
      mats.set(m, p);
      return p;
    };
    this.scene.updateMatrixWorld(true);
    this.scene.traverseVisible(o => {
      const m = o as THREE.Mesh;
      if (!m.isMesh || o === this.cap || Array.isArray(m.material)) return;
      const mat = m.material as THREE.Material;
      if (mat === this.stencilBack || mat === this.stencilFront || !(mat as THREE.MeshStandardMaterial).isMeshStandardMaterial && mat !== this.led) return;
      const g = new THREE.BufferGeometry();
      for (const k of ['position', 'normal', 'color']) if (m.geometry.attributes[k]) g.setAttribute(k, m.geometry.attributes[k]);
      if (m.geometry.index) g.setIndex(m.geometry.index);
      const e = new THREE.Mesh(g, plain(mat));
      let name = m.name, p: THREE.Object3D | null = m;
      while (p && !name) { name = p.name; p = p.parent; }
      e.name = name || 'part';
      e.matrixAutoUpdate = false;
      e.matrix.copy(m.matrixWorld);
      out.add(e);
    });
    const glb = await new GLTFExporter().parseAsync(out, {binary: true}) as ArrayBuffer;
    const sun = this.sun.position.clone().sub(this.sun.target.position).normalize().toArray();
    await fetch('/__export?name=sun.json', {method: 'POST', body: JSON.stringify({sun, ...this.sunInfo})});
    const r = await fetch('/__export', {method: 'POST', body: glb});
    return r.json();
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.frame); this.ro.disconnect(); this.controls.dispose(); this.bake.dispose();
    clearTimeout(this.sunTimer); clearTimeout(this.probeTimer);
    this.cleanup.forEach(f => f());
    this.scene.traverse(o => { const m = o as THREE.Mesh; if (m.geometry) m.geometry.dispose(); });
    this.renderer.dispose(); this.renderer.domElement.remove(); this.labels.domElement.remove();
  }
}

/** Daylight factor colour ramp: 2% slate blue, 5% sage, 10% straw, 15% gold, 25% and over amber. */
const RAMP: [number, [number, number, number]][] = [[0, [52, 74, 99]], [2, [96, 140, 160]], [5, [150, 190, 140]], [10, [214, 214, 140]], [15, [232, 196, 104]], [25, [236, 140, 72]]];
export function dfColor(v: number): [number, number, number] {
  for (let i = 1; i < RAMP.length; i++) {
    if (v <= RAMP[i][0]) {
      const [a, ca] = RAMP[i - 1], [b, cb] = RAMP[i], t = (v - a) / (b - a);
      return [0, 1, 2].map(k => Math.round(ca[k] + (cb[k] - ca[k]) * t)) as [number, number, number];
    }
  }
  return RAMP[RAMP.length - 1][1];
}
export const DF_RAMP = RAMP;

/** Glazing areas, m2, for the daylight summary. */
export const GLAZING = (() => {
  const sky = DOORS.length * SKY_BAY.w * SKY_BAY.d + (SKY_LINEAR.x1 - SKY_LINEAR.x0) * (SKY_LINEAR.z1 - SKY_LINEAR.z0);
  const clere = DOORS.length * DOOR_W * (CLERESTORY.y1 - 3.1) + 15.2 * (CLERESTORY.y1 - 3.05) + 2 * 8.8 * (CLERESTORY.y1 - CLERESTORY.y0);
  const doors = DOORS.length * (DOOR_W - 0.26) * (DOOR_H - 0.52);
  return {sky, clere, doors, floor: W * D, total: sky + clere + doors};
})();
void ENTRY; void PARAPET; void ROOF;
