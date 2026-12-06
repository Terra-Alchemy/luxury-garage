import * as THREE from 'three';
import {boxMM, Parts, rod, xf} from './geo.ts';
import type {GarageBuilder} from './garage.ts';
import {LIFT} from './layout.ts';

// Four-post storage lift, one per bay: the Rotary Direct Lift Pro Park 9 Plus (dimensions in
// layout.ts). The columns, base plates, anchors, lock ladders and power unit are static (baked
// with the building); the carriage moves: cross-beams with slider housings round the columns,
// 20" runways, four drip trays and the bottle-jack tray between them, the hydraulic cylinder
// beside the driver-side runway, and the steel approach ramps.

const {postX: PX, zF, zR, post: P, postH: PH, beamD: BD, runC, runW, runT, runZ0, runZ1, rampZ, low, rampL} = LIFT;
const LOCK = 4 * 0.0254; // lock ladder pitch

/** Columns and fixed hardware for the lift in the bay centred on x = xb. */
export function liftStatic(b: GarageBuilder, xb: number) {
  for (const sx of [-1, 1]) for (const z of [zF, zR]) {
    const x = xb + sx * PX;
    b.solid('metal', x - P / 2, 0, z - P / 2, x + P / 2, PH, z + P / 2, 0.5);
    b.plan.push({x0: x - P / 2, z0: z - P / 2, x1: x + P / 2, z1: z + P / 2, kind: 'wall'});
    // Base plate with four anchors, and the top cap.
    b.box('metal', x - 0.13, 0, z - 0.13, x + 0.13, 0.016, z + 0.13);
    for (const dx of [-0.1, 0.1]) for (const dz of [-0.1, 0.1]) b.parts.add('metal', rod({x: x + dx, y: 0.016, z: z + dz}, {x: x + dx, y: 0.05, z: z + dz}, 0.01, 6));
    b.box('metal', x - 0.095, PH, z - 0.095, x + 0.095, PH + 0.014, z + 0.095);
    // Lock ladder, seen through the slot in the inside face of the column.
    const fx = x - sx * (P / 2 + 0.004);
    b.box('rubber', fx - 0.004, 0.3, z - 0.022, fx + 0.004, PH - 0.12, z + 0.022);
    for (let y = 0.34; y < PH - 0.16; y += LOCK) b.box('metal', fx - 0.006, y, z - 0.03, fx + 0.006, y + 0.035, z + 0.03);
  }
  // Power unit on the front-left column, turned to face the door on the 90-degree bracket, and the
  // single-point lock release beside it, so the lift is run from one column.
  const x = xb - PX, z0 = zF + P / 2;
  b.box('metal', x - 0.1, 0.8, z0, x + 0.1, 1.7, z0 + 0.012);                                       // bracket
  b.box('case', x - 0.085, 0.86, z0 + 0.012, x + 0.085, 1.26, z0 + 0.17);                            // reservoir
  b.box('metal', x - 0.07, 1.26, z0 + 0.03, x + 0.07, 1.36, z0 + 0.15);                              // pump block
  b.parts.add('metal', xf(new THREE.CylinderGeometry(0.075, 0.075, 0.27, 20), {p: [x, 1.5, z0 + 0.09]})); // 115 V motor
  b.box('metal', x - 0.11, 1.4, z0 + 0.04, x - 0.075, 1.52, z0 + 0.12);                              // switch box
  b.parts.add('rubber', rod({x: x + 0.05, y: 0.86, z: z0 + 0.06}, {x: x + 0.05, y: 0.06, z: z0 + 0.04}, 0.01, 6)); // hose down to the cylinder line
  b.parts.add('metal', rod({x: x - P / 2, y: 1.12, z: zF}, {x: x - P / 2 - 0.16, y: 1.2, z: zF}, 0.012, 8)); // lock release lever
  b.box('rubber', x - P / 2 - 0.2, 1.17, zF - 0.02, x - P / 2 - 0.14, 1.23, zF + 0.02);
}

export type LiftRig = {
  bay: number;
  carriage: THREE.Group;
  ramps: THREE.Group[];
  cables: THREE.Mesh[];
  y: number;          // carriage travel, 0..rise
  target: number;
};

/** The moving parts, built lowered, in a group at x = xb. */
export function liftCarriage(xb: number, mat: THREE.Material, bay: number): LiftRig {
  const parts = new Parts();
  const k = 'm';
  const inner = runC - runW / 2; // inside edge of each runway
  // Cross-beams, top flush with the runways so the car drives over the front one, with slider
  // housings round each column.
  for (const z of [zF, zR]) {
    parts.box(k, -PX + P / 2 + 0.006, 0.004, z - BD / 2, PX - P / 2 - 0.006, low, z + BD / 2);
    for (const sx of [-1, 1]) {
      const x = sx * PX, r = P / 2 + 0.006, o = 0.118, h = 0.3;
      parts.box(k, x - o, 0.004, z - BD / 2, x - r, h, z + BD / 2);
      parts.box(k, x + r, 0.004, z - BD / 2, x + o, h, z + BD / 2);
      parts.box(k, x - r, 0.004, z + r, x + r, h, z + BD / 2);
      parts.box(k, x - r, 0.004, z - BD / 2, x + r, h, z - r);
      parts.box(k, x - o - 0.004, h, z - BD / 2 - 0.004, x + o + 0.004, h + 0.012, z + BD / 2 + 0.004);
    }
  }
  // Runways: a deck between raised edges, cross ribs, and a wheel stop at the rear beam.
  for (const sx of [-1, 1]) {
    const x0 = sx * runC - runW / 2, x1 = sx * runC + runW / 2;
    parts.box(k, x0, low - runT + 0.004, runZ1, x1, low - 0.01, runZ0, 0.6);
    parts.box(k, x0, low - 0.01, runZ1, x0 + 0.03, low + 0.02, runZ0);
    parts.box(k, x1 - 0.03, low - 0.01, runZ1, x1, low + 0.02, runZ0);
    for (let z = runZ0 - 0.15; z > runZ1 + 0.1; z -= 0.15) parts.box(k, x0 + 0.03, low - 0.01, z - 0.01, x1 - 0.03, low, z + 0.01);
    parts.box(k, x0, low, zR - BD / 2, x1, low + 0.09, zR + 0.02);
  }
  // Four drip trays hung between the runways, the bottle-jack tray across them, and the hydraulic
  // cylinder along the inside of the driver-side runway.
  const n = 4, len = (runZ0 - runZ1 - 0.06) / n;
  for (let i = 0; i < n; i++) {
    const z1 = runZ0 - 0.03 - i * len;
    parts.box(k, -inner + 0.1, low - 0.06, z1 - len + 0.012, inner - 0.02, low - 0.045, z1 - 0.012);
    parts.box(k, -inner + 0.1, low - 0.06, z1 - len + 0.012, inner - 0.02, low - 0.035, z1 - len + 0.024);
  }
  parts.box(k, -inner - 0.04, low + 0.0, LIFT.zF - 1.45, inner + 0.04, low + 0.02, LIFT.zF - 1.12);
  parts.add(k, rod({x: -inner + 0.045, y: 0.05, z: runZ0 - 0.35}, {x: -inner + 0.045, y: 0.05, z: runZ1 + 0.6}, 0.04, 16));
  parts.add(k, rod({x: -inner + 0.045, y: 0.05, z: runZ1 + 0.6}, {x: -inner + 0.045, y: 0.05, z: runZ1 + 0.1}, 0.022, 12));
  const carriage = new THREE.Group();
  carriage.name = `lift-${bay}`;
  carriage.position.x = xb;
  for (const m of parts.meshes(() => mat)) carriage.add(m);
  // Steel approach ramps, hinged at the front beam: down on the floor when lowered, flipped up
  // as a stop once raised.
  const ramps: THREE.Group[] = [];
  for (const sx of [-1, 1]) {
    const pivot = new THREE.Group();
    pivot.position.set(sx * runC, low - 0.01, rampZ);
    const ramp = new THREE.Mesh(boxMM(-runW / 2 + 0.01, -0.03, 0, runW / 2 - 0.01, 0, rampL), mat);
    for (let z = 0.1; z < rampL; z += 0.1) ramp.add(new THREE.Mesh(boxMM(-runW / 2 + 0.04, 0, z, runW / 2 - 0.04, 0.008, z + 0.02), mat));
    pivot.add(ramp);
    carriage.add(pivot);
    ramps.push(pivot);
  }
  // Lift cables: from each beam end up to the sheave under the column cap; they shorten as the
  // carriage rises (scaled each frame).
  const cables: THREE.Mesh[] = [];
  for (const sx of [-1, 1]) for (const z of [zF, zR]) {
    const c = new THREE.Mesh(new THREE.CylinderGeometry(0.0048, 0.0048, 1, 5).translate(0, 0.5, 0), mat);
    c.position.set(xb + sx * (PX - P / 2 - 0.012), 0.3, z + 0.03);
    c.userData.top = PH - 0.03;
    cables.push(c);
  }
  return {bay, carriage, ramps, cables, y: 0, target: 0};
}

export function poseLift(r: LiftRig) {
  r.carriage.position.y = r.y;
  // Ramp angle: resting on the floor when down, flipping up through the first 20 cm of travel.
  const down = Math.asin((low - 0.01) / rampL), up = -1.25;
  const t = THREE.MathUtils.smoothstep(r.y, 0.02, 0.25);
  for (const p of r.ramps) p.rotation.x = THREE.MathUtils.lerp(down, up, t);
  for (const c of r.cables) {
    c.position.y = 0.3 + r.y;
    c.scale.y = Math.max(0.01, c.userData.top - c.position.y);
  }
}
