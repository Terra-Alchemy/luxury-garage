import * as THREE from 'three';
import {Capsule} from 'three/examples/jsm/math/Capsule.js';

// First-person walk and free fly, from the Mesa Townhomes viewer (viewer/src/model/walk.ts). The
// capsule (feet to eye) is the same; here it collides with boxes instead of an octree: the
// building's walls, slab, stair and casework (static), plus the cars, lift carriages and garage
// doors wherever they are this frame (dynamic), so you can walk under a raised car but not
// through one. Flying moves the capsule along the view with no gravity or collision.

const RADIUS = 0.25;
const EYE = 1.6;
const GRAVITY = 20;
const WALK = 1.5, RUN = 3.2; // m/s
export const FLY_SPEED = 3;  // m/s, the default; Shift flies FAST_X times faster
const FAST_X = 3;
const STEPS = 5;
const UP = new THREE.Vector3(0, 1, 0);

const pressed = (k: Set<string>, ...codes: string[]) => (codes.some(c => k.has(c)) ? 1 : 0);

export class Walker {
  private collider = new Capsule(new THREE.Vector3(), new THREE.Vector3(), RADIUS);
  private velocity = new THREE.Vector3();
  private onFloor = false;
  private keys = new Set<string>();
  flying = false;
  flySpeed = FLY_SPEED;
  yaw = 0;
  pitch = 0;

  constructor(private boxes: () => THREE.Box3[]) {}

  /** Stand on the floor at (x, floorY, z), looking along yaw (radians, 0 = -z). */
  place(x: number, floorY: number, z: number, yaw: number) {
    this.collider.start.set(x, floorY + RADIUS + 0.02, z);
    this.collider.end.set(x, floorY + EYE, z);
    this.velocity.set(0, 0, 0);
    this.yaw = yaw;
    this.pitch = 0;
  }

  /** Put the eye at the camera, looking where it looks. */
  fromCamera(camera: THREE.Camera) {
    const d = camera.getWorldDirection(new THREE.Vector3());
    this.collider.end.copy(camera.position);
    this.collider.start.copy(camera.position).y -= EYE - RADIUS - 0.02;
    this.velocity.set(0, 0, 0);
    this.yaw = Math.atan2(-d.x, -d.z);
    this.pitch = Math.asin(THREE.MathUtils.clamp(d.y, -1, 1));
  }

  setFlying(on: boolean) {
    this.flying = on;
    this.velocity.set(0, 0, 0);
    this.onFloor = false;
  }

  key(code: string, down: boolean) {
    if (down) this.keys.add(code); else this.keys.delete(code);
  }

  clearKeys() { this.keys.clear(); }

  look(dx: number, dy: number) {
    this.yaw -= dx * 0.0022;
    this.pitch = THREE.MathUtils.clamp(this.pitch - dy * 0.0022, -1.5, 1.5);
  }

  moving() { return this.keys.size > 0 || (!this.flying && !this.onFloor) || this.velocity.lengthSq() > 1e-4; }

  eye() { return this.collider.end; }

  update(dt: number, camera: THREE.PerspectiveCamera) {
    dt = Math.min(dt, 0.05) / STEPS;
    const k = this.keys;
    const fwd = pressed(k, 'KeyW', 'ArrowUp') - pressed(k, 'KeyS', 'ArrowDown');
    const side = pressed(k, 'KeyD', 'ArrowRight') - pressed(k, 'KeyA', 'ArrowLeft');
    const fast = pressed(k, 'ShiftLeft', 'ShiftRight');
    const wish = new THREE.Vector3(side, 0, -fwd);
    if (this.flying) {
      const rise = pressed(k, 'KeyE', 'Space') - pressed(k, 'KeyQ', 'KeyC');
      wish.applyEuler(new THREE.Euler(this.pitch, this.yaw, 0, 'YXZ')).addScaledVector(UP, rise);
      if (wish.lengthSq() > 0) wish.normalize().multiplyScalar(this.flySpeed * (fast ? FAST_X : 1));
    } else if (wish.lengthSq() > 0) {
      wish.normalize().multiplyScalar(fast ? RUN : WALK).applyAxisAngle(UP, this.yaw);
    }
    const boxes = this.flying ? [] : this.boxes();
    for (let i = 0; i < STEPS; i++) {
      if (this.flying) {
        this.velocity.lerp(wish, 1 - Math.exp(-8 * dt));
        this.collider.translate(this.velocity.clone().multiplyScalar(dt));
        continue;
      }
      const blend = 1 - Math.exp(-(this.onFloor ? 14 : 2) * dt);
      this.velocity.x += (wish.x - this.velocity.x) * blend;
      this.velocity.z += (wish.z - this.velocity.z) * blend;
      if (this.onFloor) this.velocity.y = Math.max(this.velocity.y, 0); else this.velocity.y -= GRAVITY * dt;
      this.collider.translate(this.velocity.clone().multiplyScalar(dt));
      this.collide(boxes);
    }
    if (!this.flying && this.collider.start.y < -20) this.collider.translate(new THREE.Vector3(0, 25, 0));
    camera.position.copy(this.collider.end);
    camera.rotation.set(this.pitch, this.yaw, 0, 'YXZ');
  }

  private p = new THREE.Vector3();
  private q = new THREE.Vector3();
  private seg = new THREE.Line3();

  /** Deepest capsule-box contact: closest points between the capsule's segment and the box. */
  private hit(b: THREE.Box3) {
    const {start, end} = this.collider, r = RADIUS, p = this.p, q = this.q;
    for (const a of ['x', 'y', 'z'] as const)
      if (Math.min(start[a], end[a]) - r > b.max[a] || Math.max(start[a], end[a]) + r < b.min[a]) return null;
    this.seg.set(start, end);
    this.seg.closestPointToPoint(b.getCenter(q), true, p);
    for (let i = 0; i < 4; i++) { b.clampPoint(p, q); this.seg.closestPointToPoint(q, true, p); }
    b.clampPoint(p, q);
    const d = p.distanceTo(q);
    if (d >= r || d < 1e-6) return null;
    return {normal: p.clone().sub(q).divideScalar(d), depth: r - d};
  }

  private collide(boxes: THREE.Box3[]) {
    this.onFloor = false;
    for (let n = 0; n < 4; n++) {
      let best: {normal: THREE.Vector3; depth: number} | null = null;
      for (const b of boxes) { const h = this.hit(b); if (h && (!best || h.depth > best.depth)) best = h; }
      if (!best) return;
      if (best.normal.y > 0.05) this.onFloor = true;
      if (!this.onFloor || best.normal.y <= 0.05) this.velocity.addScaledVector(best.normal, -best.normal.dot(this.velocity));
      this.collider.translate(best.normal.multiplyScalar(best.depth));
    }
  }
}
