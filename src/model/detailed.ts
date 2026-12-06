import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {DRACOLoader} from 'three/examples/jsm/loaders/DRACOLoader.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {TONES} from './materials.ts';

// Loader for the cars in cars.ts: downloaded models cleaned up in Blender (blender/prep_car.py,
// list in assets/cars.json) into clay GLBs in public/cars. The Blender script names the materials
// by clay class and the wheels Wheel_FL/FR/RL/RR with their origin at the hub; here each class
// becomes a vertex colour on the car's one clay material, and each wheel goes on a spinner. These
// meshes are not closed solids, so the level cut shows them open rather than capped.

const TONE: Record<string, number> = {
  CarBody: TONES.car, CarDark: TONES.carDark, CarRubber: TONES.rubber, CarRim: TONES.rim, CarGlass: TONES.carGlass, CarLight: 0xdbe5e6,
  Leather: TONES.leather, Legs: TONES.metal, Rug: TONES.rug, Table: TONES.case,
};

let loader: GLTFLoader | null = null;
const cache = new Map<string, Promise<THREE.Group>>();

/** The GLB at file (relative to the page), loaded once. */
export function loadDetailed(file: string) {
  if (!loader) loader = new GLTFLoader().setDRACOLoader(new DRACOLoader().setDecoderPath('./draco/'));
  let p = cache.get(file);
  if (!p) {
    p = loader.loadAsync('./' + file).then(g => g.scene);
    cache.set(file, p);
    p.catch(() => cache.delete(file));
  }
  return p;
}

/** Plain position + normal + colour copy of a mesh, in the car's frame. */
function claySolid(m: THREE.Mesh) {
  const src = m.geometry;
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', src.attributes.position.clone());
  if (src.attributes.normal) g.setAttribute('normal', src.attributes.normal.clone());
  if (src.index) g.setIndex(src.index.clone());
  g.applyMatrix4(m.matrixWorld);
  if (!g.attributes.normal) g.computeVertexNormals();
  if (!g.index) g.setIndex([...Array(g.attributes.position.count).keys()]);
  const name = (Array.isArray(m.material) ? m.material[0] : m.material).name.replace(/\.\d+$/, '');
  const c = new THREE.Color(TONE[name] ?? TONES.car), n = g.attributes.position.count, col = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) col.set([c.r, c.g, c.b], i * 3);
  g.setAttribute('color', new THREE.BufferAttribute(col, 3));
  return g;
}

/** The loaded car as the parts a car rig needs: the body mesh and four wheel spinners. */
export function rigDetailed(scene: THREE.Object3D, mat: THREE.Material) {
  scene.updateMatrixWorld(true);
  const groups = new Map<string, THREE.BufferGeometry[]>();
  scene.traverse(o => {
    if (!(o as THREE.Mesh).isMesh) return;
    let key = 'body';
    for (let p: THREE.Object3D | null = o; p; p = p.parent) {
      const m = /^Wheel_(FL|FR|RL|RR)/.exec(p.name);
      if (m) { key = m[1]; break; }
    }
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(claySolid(o as THREE.Mesh));
  });
  const root = new THREE.Group();
  root.name = 'detailed';
  const body = new THREE.Mesh(mergeGeometries(groups.get('body') ?? [new THREE.BoxGeometry(0.01, 0.01, 0.01)], false)!, mat);
  body.name = 'body';
  body.geometry.computeBoundingBox();
  root.add(body);
  const wheels: THREE.Object3D[] = [];
  for (const k of ['FL', 'FR', 'RL', 'RR']) {
    const gs = groups.get(k);
    if (!gs) continue;
    const g = mergeGeometries(gs, false)!;
    g.computeBoundingBox();
    const bb = g.boundingBox!.clone(), c = bb.getCenter(new THREE.Vector3());
    g.translate(-c.x, -c.y, -c.z);
    const spin = new THREE.Group();
    spin.position.copy(c);
    spin.userData.radius = (bb.max.y - bb.min.y) / 2;
    spin.add(new THREE.Mesh(g, mat));
    root.add(spin);
    wheels.push(spin);
    body.geometry.boundingBox!.union(bb);
  }
  root.traverse(o => { if ((o as THREE.Mesh).isMesh) o.castShadow = o.receiveShadow = true; });
  return {root, body, wheels};
}

/** Loaded furniture (blender/prep_lounge.py) as two meshes in its own frame: the leather, which gets
 * a satin clay, and everything else, matte; each class is a vertex colour. */
export function rigProp(scene: THREE.Object3D, leather: THREE.Material, matte: THREE.Material) {
  scene.updateMatrixWorld(true);
  const parts: Record<'leather' | 'matte', THREE.BufferGeometry[]> = {leather: [], matte: []};
  scene.traverse(o => {
    const m = o as THREE.Mesh;
    if (!m.isMesh) return;
    const name = (Array.isArray(m.material) ? m.material[0] : m.material).name.replace(/\.\d+$/, '');
    parts[name === 'Leather' ? 'leather' : 'matte'].push(claySolid(m));
  });
  const root = new THREE.Group();
  root.name = 'lounge';
  for (const [k, mat] of [['leather', leather], ['matte', matte]] as const) {
    if (!parts[k].length) continue;
    const mesh = new THREE.Mesh(mergeGeometries(parts[k], false)!, mat);
    mesh.name = k;
    mesh.castShadow = mesh.receiveShadow = true;
    root.add(mesh);
  }
  return root;
}
