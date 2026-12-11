import * as THREE from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {DRACOLoader} from 'three/examples/jsm/loaders/DRACOLoader.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {MeshBVH} from 'three-mesh-bvh';
import {FLY_SPEED, Walker} from './walk.ts';
import {GarageRig, type GarageState, type RigMeta} from './rig.ts';
import {Fire} from './fire.ts';

// The A-frame garage viewer. The model is the Blender study (blender/aframe_study.py), baked by
// blender/export_web.py: its light is Cycles' (sun, sky and interior lights, with bounce), so the
// page draws no lights of its own. Ordinary surfaces carry a lightmap atlas on their second UV set,
// dense ones (plants, cacti, cars) carry the light per vertex (_irr), and procedural colours baked
// per vertex come as _alb. The only live lighting is reflection: an environment captured from the
// baked model itself, specular only, so chrome, glass, marble and metal still catch the room. The doors,
// lifts and cars move (rig.ts), and the patio fire flickers (fire.ts).

export type Mode = 'orbit' | 'walk' | 'fly';
export type Cam = {name: string; pos: number[]; target: number[]; hfov: number | null; ortho: number | null};
/** A camera to come back to: where it stands, what it looks at, and how wide it sees (degrees across). */
export type Pose = {pos: number[]; target: number[]; hfov: number};
type Lightmap = {file: string; scale: number; size: number};
type Meta = {models: string[]; samples: number; atlas: number; lightmaps: Record<string, Lightmap>; sun: number[]; cameras: Cam[]; built: string; rig?: RigMeta};
/** The floor plan for the corner map: a picture of the model cut at hand height, and the ground it covers (x across, z down). */
export type Plan = {url: string; x0: number; z0: number; x1: number; z1: number};
/** Where the camera stands on the plan and which way it looks. */
export type MapView = {x: number; z: number; fx: number; fz: number};
export type Snapshot = {mode: Mode; loaded: number; ready: boolean; error: string | null; cameras: Cam[]; samples: number; walkReady: boolean; plan: Plan | null; garage: GarageState | null};
export const WALK_FOV = 100; // degrees across, the default in walk and fly

const BASE = './aframe/';
const SKY = new THREE.Color().setRGB(0.66, 0.74, 0.84, THREE.LinearSRGBColorSpace);
const PLAN_CUT = 1.52; // m, as the Plan cut (5 ft)
const PLAN_PX = 900; // the plan picture's longer side, in pixels
const INK = new THREE.Color('#263a33');
const MAX_POLAR = Math.PI * 0.495; // orbiting stops just short of level with what it looks at

/** The fragment light chunk without three's diffuse image-based light: the bake is the diffuse light. */
const SPEC_ONLY = THREE.ShaderChunk.lights_fragment_maps.replace(/iblIrradiance \+= getIBLIrradiance\( geometryNormal \);/, '');

export class AframeViewer {
  private renderer: THREE.WebGLRenderer;
  private scene = new THREE.Scene();
  private camera = new THREE.PerspectiveCamera(45, 1, 0.05, 2000);
  private controls: OrbitControls;
  private model: THREE.Group | null = null;
  private meta: Meta | null = null;
  private clip = new THREE.Plane(new THREE.Vector3(0, -1, 0), 1000);
  private walker: Walker;
  private bvh: MeshBVH | null = null;
  private mode: Mode = 'orbit';
  private needs = true;
  private frame = 0;
  private clock = new THREE.Clock();
  private exposure = 1;
  private reflections = 1;
  private cutM = 1000;
  private hfov = 60;
  private mats: THREE.MeshStandardMaterial[] = [];
  private saved = {pos: new THREE.Vector3(), target: new THREE.Vector3(), hfov: 60};
  private state: Snapshot = {mode: 'orbit', loaded: 0, ready: false, error: null, cameras: [], samples: 0, walkReady: false, plan: null, garage: null};
  private rig: GarageRig | null = null;
  private fire = new Fire(this.clip);
  private gains = new Map<string, {value: number}>();
  private walkFov = WALK_FOV;
  private ro: ResizeObserver;
  private cleanup: (() => void)[] = [];
  center = new THREE.Vector3();
  private bounds = new THREE.Box3();
  private lastView = '';
  onView: ((v: MapView) => void) | null = null;

  constructor(private host: HTMLElement, private onState: (s: Snapshot) => void) {
    const r = this.renderer = new THREE.WebGLRenderer({antialias: true, powerPreference: 'high-performance'});
    r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    r.localClippingEnabled = true;
    r.toneMapping = THREE.AgXToneMapping;
    r.toneMappingExposure = 1;
    host.prepend(r.domElement);
    this.scene.background = SKY.clone();

    this.controls = new OrbitControls(this.camera, r.domElement);
    this.controls.enableDamping = true;
    this.controls.maxPolarAngle = MAX_POLAR;
    this.controls.addEventListener('change', () => this.render());
    this.walker = new Walker(() => this.bvh, () => this.rig?.colliders() ?? []);

    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(host);
    this.resize();
    this.bindInput();
    this.loop();
    void this.load();
  }

  private set(p: Partial<Snapshot>) { Object.assign(this.state, p); this.onState({...this.state}); }

  private async load() {
    try {
      const meta = this.meta = await (await fetch(BASE + 'aframe.json')).json() as Meta;
      this.set({cameras: meta.cameras.filter(c => c.hfov), samples: meta.samples});
      const tl = new THREE.TextureLoader();
      const lms = new Map<string, THREE.Texture>();
      const lmLoads = Object.entries(meta.lightmaps).map(async ([k, l]) => {
        const t = await tl.loadAsync(BASE + l.file);
        t.flipY = false; t.colorSpace = THREE.SRGBColorSpace; t.channel = 1;
        t.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        lms.set(k, t);
      });
      const loader = new GLTFLoader().setDRACOLoader(new DRACOLoader().setDecoderPath('./draco/'));
      const got = meta.models.map(() => ({loaded: 0, total: 0}));
      const progress = () => {
        const t = got.reduce((s, g) => s + g.total, 0);
        if (t) this.set({loaded: got.reduce((s, g) => s + g.loaded, 0) / t * (got.every(g => g.total) ? 1 : 0.5)});
      };
      const parts = await Promise.all(meta.models.map((f, i) => loader.loadAsync(BASE + f, e => { got[i] = {loaded: e.loaded, total: e.total}; progress(); })));
      await Promise.all(lmLoads);
      const model = this.model = new THREE.Group();
      for (const g of parts) model.add(g.scene);
      this.prepare(model, lms);
      this.scene.add(model);
      if (meta.rig?.doors) {
        this.rig = new GarageRig(model, meta.rig, () => { this.set({garage: this.rig!.state()}); this.render(); }, this.gains, [this.clip]);
        this.set({garage: this.rig.state()});
        if (import.meta.env.DEV) (window as unknown as {__rig: GarageRig}).__rig = this.rig;   // for poking at it from devtools
      }
      // The building's middle, from the joined atlas of the shell and roof (the site around it is far larger).
      model.updateMatrixWorld(true);
      this.fire.finish(this.scene);
      const box = new THREE.Box3();
      model.traverse(o => { if (/^Atlas[ _][023]$/.test(o.name)) box.expandByObject(o); }); // the loader writes 'Atlas 0' as Atlas_0
      if (box.isEmpty()) box.setFromObject(model);
      box.getCenter(this.center);
      this.bounds.copy(box);
      this.reflect();
      this.set({plan: this.drawPlan()});
      this.view('Overview');
      this.set({ready: true, loaded: 1});
    } catch (e) {
      console.error(e);
      this.set({error: String(e)});
    }
  }

  /** Light and reflection on every material: the lightmap atlas or the per-vertex light, and the clip plane. */
  private prepare(root: THREE.Object3D, lms: Map<string, THREE.Texture>) {
    const cache = new Map<string, THREE.MeshStandardMaterial>();
    const meta = this.meta!;
    root.traverse(o => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      // glTF node extras land on the node, which is the parent group when a mesh has several materials
      const ud: {lm?: string; vlm?: number; glass?: number; move?: string; flame?: number} = {};
      for (let p: THREE.Object3D | null = mesh; p && p !== root; p = p.parent) for (const [k, v] of Object.entries(p.userData)) if (!(k in ud)) (ud as Record<string, unknown>)[k] = v;
      if (ud.flame) { this.fire.adopt(mesh, ud.flame === 2); return; }
      const g = mesh.geometry;
      const lmKey = ud.lm !== undefined && lms.has(String(ud.lm)) && g.attributes.uv1 ? String(ud.lm) : null;
      const vIrr = !lmKey && !!g.attributes._irr;
      const src = mesh.material as THREE.MeshStandardMaterial;
      // a car (body or wheel) gets its own materials, with a light gain for when it drives out into the sun
      const carId = vIrr && ud.move && /^(car|wheel):/.test(ud.move) ? ud.move.split(':')[1] : null;
      const gain = carId ? this.gains.get(carId) ?? this.gains.set(carId, {value: 1}).get(carId)! : null;
      const key = `${src.uuid}|${lmKey ?? (vIrr ? 'v' : '-')}${carId ? '|' + carId : ''}`;
      let m = cache.get(key);
      if (!m) {
        m = src.clone();
        const mu = src.userData as {foliage?: number; valb?: number; vemit?: number; glass?: number};
        m.clippingPlanes = [this.clip];
        m.envMapIntensity = 1;
        if (mu.foliage) { m.alphaTest = 0.5; m.transparent = false; m.side = THREE.DoubleSide; m.alphaToCoverage = true; }
        if (mu.glass || ud.glass) { m.transparent = true; m.depthWrite = false; m.side = THREE.DoubleSide; m.roughness = 0.03; m.metalness = 0; }
        if (m.map) m.map.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        const lit = lmKey || vIrr, valb = !!mu.valb && !!g.attributes._alb, vemit = !!mu.vemit, cut = !!mu.foliage && !!m.map;
        if (lmKey) { m.lightMap = lms.get(lmKey)!; m.lightMapIntensity = meta.lightmaps[lmKey].scale * Math.PI; }
        m.onBeforeCompile = sh => {
          if (vIrr || valb) {
            sh.vertexShader = sh.vertexShader
              .replace('#include <common>', `#include <common>\n${vIrr ? 'attribute vec3 _irr; varying vec3 vIrr;' : ''}\n${valb ? 'attribute vec3 _alb; varying vec3 vAlb;' : ''}`)
              .replace('#include <begin_vertex>', `#include <begin_vertex>\n${vIrr ? 'vIrr = _irr;' : ''}\n${valb ? 'vAlb = _alb;' : ''}`);
            sh.fragmentShader = sh.fragmentShader
              .replace('#include <common>', `#include <common>\n${vIrr ? 'varying vec3 vIrr;' : ''}\n${valb ? 'varying vec3 vAlb;' : ''}`);
          }
          if (valb) sh.fragmentShader = sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>\n${vemit ? '' : 'diffuseColor.rgb *= vAlb;'}`);
          if (vemit) sh.fragmentShader = sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance = vAlb;');
          // A cut-out picture's smaller mip levels average its clear ground into the leaves, so at a distance the
          // alpha falls under the cut and the foliage thins to sky. Lift the alpha with the mip level to keep it whole.
          if (cut) sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
  { vec2 t = vMapUv * vec2(textureSize(map, 0)); diffuseColor.a *= 1.0 + 0.25 * max(0.0, 0.5 * log2(max(dot(dFdx(t), dFdx(t)), dot(dFdy(t), dFdy(t))))); }`);
          if (gain) { sh.uniforms.uGain = gain; sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nuniform float uGain;'); }
          sh.fragmentShader = sh.fragmentShader.replace('#include <lights_fragment_maps>', (lit ? SPEC_ONLY : THREE.ShaderChunk.lights_fragment_maps)
            + (vIrr ? `\n#if defined( RE_IndirectDiffuse )\n irradiance += vIrr * PI${gain ? ' * uGain' : ''};\n#endif\n` : ''));
        };
        m.customProgramCacheKey = () => key.split('|')[1] + (valb ? 'a' : '') + (vemit ? 'e' : '') + (lit ? 'L' : '') + (gain ? 'g' : '') + (cut ? 'c' : '');
        cache.set(key, m);
        this.mats.push(m);
      }
      mesh.material = m;
      mesh.matrixAutoUpdate = false;
      mesh.updateMatrix();
    });
  }

  /** Reflections: a cube map of the baked model from the middle of the room, prefiltered for roughness. */
  private reflect() {
    const target = new THREE.WebGLCubeRenderTarget(512, {type: THREE.HalfFloatType});
    const cube = new THREE.CubeCamera(0.1, 500, target);
    cube.position.set(this.center.x, 1.4, this.center.z);
    this.scene.add(cube);
    const saved = this.clip.constant;
    this.clip.constant = 1000;
    cube.update(this.renderer, this.scene);
    this.clip.constant = saved;
    const pm = new THREE.PMREMGenerator(this.renderer);
    const env = pm.fromCubemap(target.texture);
    this.scene.environment = env.texture;
    this.scene.remove(cube);
    target.dispose(); pm.dispose();
    this.render();
  }

  private ensureBVH() {
    if (this.bvh || !this.model) return;
    const geos: THREE.BufferGeometry[] = [];
    this.model.updateMatrixWorld(true);
    this.model.traverse(o => {
      const m = o as THREE.Mesh;
      if (!m.isMesh) return;
      const mat = m.material as THREE.MeshStandardMaterial;
      if (mat.alphaTest > 0) return; // leaves: walk through them
      if (m.userData.noCollide || GarageRig.moving(m)) return; // moving parts collide on their own (rig.colliders)
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', m.geometry.attributes.position.clone());
      g.setIndex(m.geometry.index ? m.geometry.index.clone() : [...Array(m.geometry.attributes.position.count).keys()]);
      g.applyMatrix4(m.matrixWorld);
      geos.push(g);
    });
    const merged = mergeGeometries(geos, false);
    geos.forEach(g => g.dispose());
    this.bvh = new MeshBVH(merged);
    this.set({walkReady: true});
  }

  private resize() {
    const w = this.host.clientWidth, h = this.host.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.applyFov();
    this.render();
  }

  /** Horizontal field of view held as the window changes shape, as Blender's cameras do (sensor fit auto). */
  private applyFov() {
    const a = this.camera.aspect, h = THREE.MathUtils.degToRad(this.hfov);
    const v = a >= 1 ? 2 * Math.atan(Math.tan(h / 2) / a) : h;
    this.camera.fov = THREE.MathUtils.radToDeg(v);
    this.camera.updateProjectionMatrix();
  }

  render() { this.needs = true; }

  /**
   * The near plane follows the orbit distance: 5 cm close in, moving out as the camera backs away. The depth buffer
   * spreads its 24 bits from near to far, mostly close to near, so with a fixed 5 cm the surfaces that lie a centimetre
   * or two apart (paving on the ground, the FJ40's plinth on the paving, the roof's layers) fought from about
   * 100 m out and flickered as the view moved. Walking and flying keep 5 cm.
   */
  private fitNear() {
    const c = this.camera;
    const near = this.mode === 'orbit' ? THREE.MathUtils.clamp(c.position.distanceTo(this.controls.target) * 0.005, 0.05, 2) : 0.05;
    if (Math.abs(near - c.near) > 1e-4) { c.near = near; c.updateProjectionMatrix(); }
  }

  private loop = () => {
    this.frame = requestAnimationFrame(this.loop);
    const dt = Math.min(this.clock.getDelta(), 0.1);
    let moving = false;
    if (this.mode !== 'orbit') { moving = this.walker.moving(); this.walker.update(dt, this.camera); }
    else moving = this.controls.update();
    if (this.rig?.update(dt)) moving = true;
    if (this.fire.update(dt, this.camera)) moving = true;
    if (this.needs || moving) {
      this.fitNear();
      this.renderer.toneMappingExposure = this.exposure;
      this.renderer.render(this.scene, this.camera);
      this.needs = false;
      this.feedMap();
    }
  };

  private feedMap() {
    if (!this.onView) return;
    const c = this.camera, d = c.getWorldDirection(new THREE.Vector3());
    const v = {x: c.position.x, z: c.position.z, fx: d.x, fz: d.z};
    const k = `${v.x.toFixed(2)} ${v.z.toFixed(2)} ${Math.atan2(v.fz, v.fx).toFixed(2)}`;
    if (k !== this.lastView) { this.lastView = k; this.onView(v); }
  }
  /** Ask for the camera's place on the plan again (when the map first appears). */
  refeed() { this.lastView = ''; this.feedMap(); }

  /**
   * The floor plan: the baked model from straight above, cut at hand height. Solids the cut opens
   * (walls, casework) are drawn in ink: their inner faces are painted first, then the model over
   * them, held back a hair so that only the faces seen inside a cut solid stay ink.
   */
  private drawPlan(): Plan | null {
    const r = this.renderer, model = this.model, b = this.bounds;
    if (!model || b.isEmpty()) return null;
    const pad = 1.2;
    const x0 = b.min.x - pad, x1 = b.max.x + pad, z0 = b.min.z - pad, z1 = b.max.z + pad;
    const s = PLAN_PX / Math.max(x1 - x0, z1 - z0);
    const pw = Math.round((x1 - x0) * s), ph = Math.round((z1 - z0) * s);
    const cam = new THREE.OrthographicCamera(-(x1 - x0) / 2, (x1 - x0) / 2, (z1 - z0) / 2, -(z1 - z0) / 2, 0.1, 80);
    cam.position.set((x0 + x1) / 2, PLAN_CUT + 30, (z0 + z1) / 2);
    cam.up.set(0, 0, -1); // north (-z) up, x to the right
    cam.lookAt(cam.position.x, 0, cam.position.z);
    cam.updateMatrixWorld();

    const ink = new THREE.MeshBasicMaterial({color: INK, side: THREE.BackSide, clippingPlanes: [this.clip]});
    // each mesh with its material and its own visibility (the rig hides parts it isn't using), put back after
    const meshes: [THREE.Mesh, THREE.Material, boolean][] = [];
    model.traverse(o => { const m = o as THREE.Mesh; if (m.isMesh) meshes.push([m, m.material as THREE.Material, m.visible]); });
    const saved = {clip: this.clip.constant, pr: r.getPixelRatio(), auto: r.autoClear, exp: r.toneMappingExposure, bg: this.scene.background};
    this.clip.constant = PLAN_CUT;
    r.setPixelRatio(1); r.setSize(pw, ph, false);
    r.toneMappingExposure = 1;
    this.scene.background = new THREE.Color('#f7f8f3');
    // 1: inner faces in ink (glass and leaves left out)
    for (const [m, mat] of meshes) {
      const sm = mat as THREE.MeshStandardMaterial;
      if (sm.transparent || sm.alphaTest > 0) m.visible = false; else m.material = ink;
    }
    r.render(this.scene, cam);
    // 2: the model over it, pushed back slightly so it loses to the ink only on the same face
    for (const [m, mat, vis] of meshes) {
      m.visible = vis; m.material = mat;
      mat.polygonOffset = true; mat.polygonOffsetFactor = 1; mat.polygonOffsetUnits = 4;
    }
    r.autoClear = false;
    r.render(this.scene, cam);
    const out = document.createElement('canvas');
    out.width = pw; out.height = ph;
    out.getContext('2d')!.drawImage(r.domElement, 0, 0, pw, ph, 0, 0, pw, ph);

    for (const [, mat] of meshes) mat.polygonOffset = false;
    ink.dispose();
    r.autoClear = saved.auto; r.toneMappingExposure = saved.exp;
    this.scene.background = saved.bg; this.clip.constant = saved.clip;
    r.setPixelRatio(saved.pr);
    this.resize();
    return {url: out.toDataURL('image/webp', 0.9), x0, z0, x1, z1};
  }

  /** Where the camera is now, to save. Walking or flying it orbits nothing, so it looks at a point 4 m ahead. */
  pose(): Pose {
    const c = this.camera;
    const t = this.mode === 'orbit' ? this.controls.target : c.getWorldDirection(new THREE.Vector3()).multiplyScalar(4).add(c.position);
    const mm = (v: THREE.Vector3) => v.toArray().map(n => Math.round(n * 1000) / 1000);
    return {pos: mm(c.position), target: mm(t), hfov: Math.round(this.hfov * 10) / 10};
  }

  /** A named Blender camera, 'Overview' (outside, from the south-west), 'Plan' (from above), or a saved pose. */
  view(v: string | Pose) {
    this.setMode('orbit');
    const c = this.camera, ctl = this.controls, cen = this.center;
    const name = typeof v === 'string' ? v : '';
    const cam = typeof v === 'string' ? this.meta?.cameras.find(x => x.name === v) : v;
    ctl.maxPolarAngle = MAX_POLAR;
    // drop what is left of the last drag's glide, or it carries the camera on past the view
    ctl.enableDamping = false; ctl.update(); ctl.enableDamping = true;
    if (cam && cam.hfov) {
      c.position.fromArray(cam.pos); ctl.target.fromArray(cam.target); this.hfov = cam.hfov;
      // A pose saved while looking up (flying, or from the floor) sits under what it looks at: let the orbit reach it.
      if (typeof v !== 'string') {
        const d = c.position.clone().sub(ctl.target);
        if (d.lengthSq() > 0) ctl.maxPolarAngle = Math.max(MAX_POLAR, Math.min(d.angleTo(c.up) + 1e-3, Math.PI - 0.01));
      }
    } else if (name === 'Plan') {
      c.position.set(cen.x, 42, cen.z + 0.01); ctl.target.set(cen.x, 0, cen.z); this.hfov = 50;
    } else {
      ctl.target.set(cen.x, 2.4, cen.z);
      c.position.set(cen.x - 26, 10.5, cen.z + 5); this.hfov = 55; // from the west, above: the glass gable in the sun
    }
    this.applyFov(); ctl.update(); this.render();
  }

  setMode(m: Mode) {
    if (m === this.mode) return;
    const c = this.camera, w = this.walker;
    if (m !== 'orbit') this.ensureBVH();
    if (this.mode === 'orbit') {
      this.saved.pos.copy(c.position); this.saved.target.copy(this.controls.target); this.saved.hfov = this.hfov;
      this.controls.enabled = false;
      this.hfov = this.walkFov; this.applyFov();
    }
    if (m === 'orbit') {
      w.clearKeys();
      this.hfov = this.saved.hfov; this.applyFov();
      c.position.copy(this.saved.pos); this.controls.target.copy(this.saved.target);
      this.controls.enabled = true; this.controls.update();
      this.clip.constant = this.cutM;
    } else {
      if (m === 'walk') this.placeWalker();
      else if (this.mode === 'orbit') w.fromCamera(c);
      w.setFlying(m === 'fly');
      this.clip.constant = m === 'walk' ? 1000 : this.cutM;
    }
    this.mode = m; this.render(); this.set({mode: m});
  }

  /** Walk from where the camera is, if that is over a floor inside; otherwise from the lounge. */
  private placeWalker() {
    const c = this.camera, bvh = this.bvh;
    const tryAt = (p: THREE.Vector3, d: THREE.Vector3) => {
      if (!bvh) return false;
      const hit = bvh.raycastFirst(new THREE.Ray(new THREE.Vector3(p.x, Math.min(p.y, 3.2), p.z), new THREE.Vector3(0, -1, 0)), THREE.DoubleSide);
      if (!hit || hit.point.y > 1.2 || hit.point.y < -0.5) return false;
      this.walker.place(p.x, hit.point.y, p.z, Math.atan2(-d.x, -d.z));
      return true;
    };
    const d = c.getWorldDirection(new THREE.Vector3());
    const inside = Math.abs(c.position.x - this.center.x) < 9 && Math.abs(c.position.z - this.center.z) < 6 && c.position.y < 5;
    if (inside && tryAt(c.position, d)) return;
    const start = this.meta?.cameras.find(x => x.name === 'lounge interior') ?? this.meta?.cameras.find(x => x.hfov);
    if (start) {
      const p = new THREE.Vector3().fromArray(start.pos), t = new THREE.Vector3().fromArray(start.target);
      if (tryAt(p, t.sub(p).normalize())) return;
    }
    this.walker.place(this.center.x, 0.02, this.center.z, 0);
  }

  setCut(m: number | null) { this.cutM = m ?? 1000; if (this.mode !== 'walk') { this.clip.constant = this.cutM; this.render(); } }
  setExposure(ev: number) { this.exposure = 2 ** ev; this.render(); }
  setReflections(k: number) { this.reflections = k; for (const m of this.mats) m.envMapIntensity = k; this.render(); }
  setFlySpeed(v: number) { this.walker.flySpeed = v; }
  setWalkFov(deg: number) { this.walkFov = deg; if (this.mode !== 'orbit') { this.hfov = deg; this.applyFov(); this.render(); } }
  /** Hold or let go of a walk/fly key (a KeyboardEvent code) from an on-screen button, for touch screens. */
  press(code: string, down: boolean) { if (this.mode === 'orbit') return; this.walker.key(code, down); this.render(); }
  /** The doors, lifts and cars (null until the model is in, or if the bake has no rig). */
  get garage() { return this.rig; }
  static readonly FLY = FLY_SPEED;

  private bindInput() {
    const canvas = this.renderer.domElement;
    const onKey = (e: KeyboardEvent) => {
      if (this.mode === 'orbit') return;
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement) return;
      if (e.type === 'keydown' && e.code === 'KeyF' && !e.repeat) { this.setMode(this.mode === 'walk' ? 'fly' : 'walk'); return; }
      if (e.type === 'keydown' && e.code === 'Escape') { this.setMode('orbit'); return; }
      this.walker.key(e.code, e.type === 'keydown');
      if (e.code.startsWith('Arrow') || e.code === 'Space') e.preventDefault();
    };
    let dragging = false, lx = 0, ly = 0;
    const onDown = (e: PointerEvent) => { if (this.mode === 'orbit' || e.button !== 0) return; dragging = true; lx = e.clientX; ly = e.clientY; canvas.classList.add('looking'); canvas.setPointerCapture(e.pointerId); };
    const onUp = () => { dragging = false; canvas.classList.remove('looking'); };
    const onMove = (e: PointerEvent) => {
      if (this.mode === 'orbit' || !dragging) return;
      this.walker.look(e.clientX - lx, e.clientY - ly); lx = e.clientX; ly = e.clientY; this.render();
    };
    const onBlur = () => { this.walker.clearKeys(); onUp(); };
    window.addEventListener('keydown', onKey); window.addEventListener('keyup', onKey);
    canvas.addEventListener('pointerdown', onDown); window.addEventListener('pointerup', onUp);
    canvas.addEventListener('pointermove', onMove); window.addEventListener('blur', onBlur);
    this.cleanup.push(() => {
      window.removeEventListener('keydown', onKey); window.removeEventListener('keyup', onKey);
      canvas.removeEventListener('pointerdown', onDown); window.removeEventListener('pointerup', onUp);
      canvas.removeEventListener('pointermove', onMove); window.removeEventListener('blur', onBlur);
    });
  }

  dispose() {
    cancelAnimationFrame(this.frame); this.ro.disconnect(); this.controls.dispose();
    this.cleanup.forEach(f => f());
    this.renderer.dispose(); this.renderer.domElement.remove();
  }
}
