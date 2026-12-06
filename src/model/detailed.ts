import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {DRACOLoader} from 'three/examples/jsm/loaders/DRACOLoader.js';
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js';
import {TONES} from './materials.ts';

// Detailed cars: downloaded models cleaned up in Blender (blender/prep_car.py, list in
// assets/cars.json) into clay GLBs in public/cars. One can stand in for the massing model in a
// slot. The Blender script names the materials by clay class and the wheels Wheel_FL/FR/RL/RR with
// their origin at the hub; here each class becomes a vertex colour on the car's one clay material,
// and each wheel goes on a spinner. These meshes are not closed solids, so the level cut shows them
// open rather than capped.

export type DetailedCar = {
  id: string; slot: string; make: string; model: string;
  author: string; license: string; url: string; file: string;
};

export const DETAILED: DetailedCar[] = [
  {id: 'gt3-992', slot: 'gt3rs', make: 'Porsche', model: '911 GT3 (992)', author: 'sohyalebret', license: 'CC BY 4.0',
    url: 'https://sketchfab.com/3d-models/porsche-911-gt3-2022-39df8be273464c6980171f5758bfde97', file: 'cars/gt3-992.glb'},
  {id: '911-classic', slot: 'gt3rs', make: 'Porsche', model: '911 (classic)', author: 'PapaX007', license: 'CC BY 4.0',
    url: 'https://sketchfab.com/3d-models/porsche-911-5eb2c59dd6f24b56af57d3e9fc29bf14', file: 'cars/911-classic.glb'},
  {id: '911-1964', slot: 'gt3rs', make: 'Porsche', model: '911 (1964)', author: 'tonielpro520', license: 'CC BY 4.0',
    url: 'https://sketchfab.com/3d-models/1964-porsche-911-ab60b9e064e645ab96aeabe7772e4d49', file: 'cars/911-1964.glb'},
  {id: '911-singer', slot: 'gt3rs', make: 'Porsche', model: '911 Reimagined by Singer', author: 'weecheehong', license: 'CC BY 4.0',
    url: 'https://sketchfab.com/3d-models/porsche-911-singer-30a53572d4384db88831b5198fe470d1', file: 'cars/911-singer.glb'},
  {id: '930-turbo', slot: 'gt3rs', make: 'Porsche', model: '911 Turbo (930, 1975)', author: 'lionsharp', license: 'CC BY 4.0',
    url: 'https://sketchfab.com/3d-models/free-1975-porsche-911-930-turbo-8568d9d14a994b9cae59499f0dbed21e', file: 'cars/930-turbo.glb'},
];

const TONE: Record<string, number> = {
  CarBody: TONES.car, CarDark: TONES.carDark, CarRubber: TONES.rubber, CarRim: TONES.rim, CarGlass: TONES.carGlass, CarLight: 0xdbe5e6,
};

let loader: GLTFLoader | null = null;
const cache = new Map<string, Promise<THREE.Group>>();

export function loadDetailed(d: DetailedCar) {
  if (!loader) loader = new GLTFLoader().setDRACOLoader(new DRACOLoader().setDecoderPath('./draco/'));
  let p = cache.get(d.id);
  if (!p) {
    p = loader.loadAsync('./' + d.file).then(g => g.scene);
    cache.set(d.id, p);
    p.catch(() => cache.delete(d.id));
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
