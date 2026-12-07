import * as THREE from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';
import {DRACOLoader} from 'three/examples/jsm/loaders/DRACOLoader.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {MeshBVH} from 'three-mesh-bvh';
import {FLY_SPEED, Walker} from './walk.ts';

// The A-frame garage viewer. The model is the Blender study (blender/aframe_study.py), baked by
// blender/export_web.py: its light is Cycles' (sun, sky and interior lights, with bounce), so the
// page draws no lights of its own. Ordinary surfaces carry a lightmap atlas on their second UV set,
// dense ones (plants, cacti, cars) carry the light per vertex (_irr), and procedural colours baked
// per vertex come as _alb. The only live lighting is reflection: an environment captured from the
// baked model itself, specular only, so chrome, glass, marble and metal still catch the room.

export type Mode = 'orbit' | 'walk' | 'fly';
export type Cam = {name: string; pos: number[]; target: number[]; hfov: number | null; ortho: number | null};
type Lightmap = {file: string; scale: number; size: number};
type Meta = {models: string[]; samples: number; atlas: number; lightmaps: Record<string, Lightmap>; sun: number[]; cameras: Cam[]; built: string};
export type Snapshot = {mode: Mode; loaded: number; ready: boolean; error: string | null; cameras: Cam[]; samples: number; walkReady: boolean};

const BASE = './aframe/';
const SKY = new THREE.Color().setRGB(0.66, 0.74, 0.84, THREE.LinearSRGBColorSpace);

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
  private state: Snapshot = {mode: 'orbit', loaded: 0, ready: false, error: null, cameras: [], samples: 0, walkReady: false};
  private ro: ResizeObserver;
  private cleanup: (() => void)[] = [];
  center = new THREE.Vector3();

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
    this.controls.maxPolarAngle = Math.PI * 0.495;
    this.controls.addEventListener('change', () => this.render());
    this.walker = new Walker(() => this.bvh);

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
      // The building's middle, from the joined atlas of the shell and roof (the site around it is far larger).
      model.updateMatrixWorld(true);
      const box = new THREE.Box3();
      model.traverse(o => { if (/^Atlas[ _][023]$/.test(o.name)) box.expandByObject(o); }); // the loader writes 'Atlas 0' as Atlas_0
      if (box.isEmpty()) box.setFromObject(model);
      box.getCenter(this.center);
      this.reflect();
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
      const ud: {lm?: string; vlm?: number; glass?: number} = {};
      for (let p: THREE.Object3D | null = mesh; p && p !== root; p = p.parent) for (const [k, v] of Object.entries(p.userData)) if (!(k in ud)) (ud as Record<string, unknown>)[k] = v;
      const g = mesh.geometry;
      const lmKey = ud.lm !== undefined && lms.has(String(ud.lm)) && g.attributes.uv1 ? String(ud.lm) : null;
      const vIrr = !lmKey && !!g.attributes._irr;
      const src = mesh.material as THREE.MeshStandardMaterial;
      const key = `${src.uuid}|${lmKey ?? (vIrr ? 'v' : '-')}`;
      let m = cache.get(key);
      if (!m) {
        m = src.clone();
        const mu = src.userData as {foliage?: number; valb?: number; vemit?: number; glass?: number};
        m.clippingPlanes = [this.clip];
        m.envMapIntensity = 1;
        if (mu.foliage) { m.alphaTest = 0.5; m.transparent = false; m.side = THREE.DoubleSide; m.alphaToCoverage = true; }
        if (mu.glass || ud.glass) { m.transparent = true; m.depthWrite = false; m.side = THREE.DoubleSide; m.roughness = 0.03; m.metalness = 0; }
        if (m.map) m.map.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
        const lit = lmKey || vIrr, valb = !!mu.valb && !!g.attributes._alb, vemit = !!mu.vemit;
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
          sh.fragmentShader = sh.fragmentShader.replace('#include <lights_fragment_maps>', (lit ? SPEC_ONLY : THREE.ShaderChunk.lights_fragment_maps)
            + (vIrr ? '\n#if defined( RE_IndirectDiffuse )\n irradiance += vIrr * PI;\n#endif\n' : ''));
        };
        m.customProgramCacheKey = () => key.split('|')[1] + (valb ? 'a' : '') + (vemit ? 'e' : '') + (lit ? 'L' : '');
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

  private loop = () => {
    this.frame = requestAnimationFrame(this.loop);
    const dt = Math.min(this.clock.getDelta(), 0.1);
    let moving = false;
    if (this.mode !== 'orbit') { moving = this.walker.moving(); this.walker.update(dt, this.camera); }
    else moving = this.controls.update();
    if (this.needs || moving) {
      this.renderer.toneMappingExposure = this.exposure;
      this.renderer.render(this.scene, this.camera);
      this.needs = false;
    }
  };

  /** A named Blender camera, or 'Overview' (outside, from the south-west) or 'Plan' (from above). */
  view(name: string) {
    this.setMode('orbit');
    const c = this.camera, ctl = this.controls, cen = this.center;
    const cam = this.meta?.cameras.find(x => x.name === name);
    if (cam && cam.hfov) {
      c.position.fromArray(cam.pos); ctl.target.fromArray(cam.target); this.hfov = cam.hfov;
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
      this.hfov = 80; this.applyFov();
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
