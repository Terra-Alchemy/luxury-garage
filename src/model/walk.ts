import * as THREE from 'three';
import {MeshBVH} from 'three-mesh-bvh';

// First-person walk and free fly. The body is a capsule (feet to eye) pushed out of the model's
// triangles through a BVH (three-mesh-bvh's character-controller method), so you can walk the
// floor, sit against the sofa and stop at the glass, but not pass through walls. Flying moves the
// eye along the view with no gravity or collision.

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
  private seg = new THREE.Line3(new THREE.Vector3(), new THREE.Vector3()); // start = feet sphere centre, end = eye
  private velocity = new THREE.Vector3();
  private onFloor = false;
  private keys = new Set<string>();
  flying = false;
  flySpeed = FLY_SPEED;
  yaw = 0;
  pitch = 0;

  constructor(private bvh: () => MeshBVH | null) {}

  /** Stand on the floor at (x, floorY, z), looking along yaw (radians, 0 = -z). */
  place(x: number, floorY: number, z: number, yaw: number, pitch = 0) {
    this.seg.start.set(x, floorY + RADIUS + 0.02, z);
    this.seg.end.set(x, floorY + EYE, z);
    this.velocity.set(0, 0, 0);
    this.yaw = yaw;
    this.pitch = pitch;
  }

  /** Put the eye at the camera, looking where it looks. */
  fromCamera(camera: THREE.Camera) {
    const d = camera.getWorldDirection(new THREE.Vector3());
    this.seg.end.copy(camera.position);
    this.seg.start.copy(camera.position).y -= EYE - RADIUS - 0.02;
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

  eye() { return this.seg.end; }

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
    const bvh = this.flying ? null : this.bvh();
    for (let i = 0; i < STEPS; i++) {
      if (this.flying || !bvh) {
        this.velocity.lerp(wish, 1 - Math.exp(-8 * dt));
        this.translate(this.velocity.clone().multiplyScalar(dt));
        continue;
      }
      const blend = 1 - Math.exp(-(this.onFloor ? 14 : 2) * dt);
      this.velocity.x += (wish.x - this.velocity.x) * blend;
      this.velocity.z += (wish.z - this.velocity.z) * blend;
      if (this.onFloor) this.velocity.y = Math.max(this.velocity.y, 0); else this.velocity.y -= GRAVITY * dt;
      this.translate(this.velocity.clone().multiplyScalar(dt));
      this.collide(bvh, dt);
    }
    if (!this.flying && this.seg.start.y < -20) this.translate(new THREE.Vector3(0, 25, 0));
    camera.position.copy(this.seg.end);
    camera.rotation.set(this.pitch, this.yaw, 0, 'YXZ');
  }

  private translate(v: THREE.Vector3) { this.seg.start.add(v); this.seg.end.add(v); }

  private box = new THREE.Box3();
  private tri = new THREE.Vector3();
  private cap = new THREE.Vector3();
  private moved = new THREE.Line3();

  /** Push the capsule out of every triangle it overlaps, then read the push as floor or wall. */
  private collide(bvh: MeshBVH, dt: number) {
    const s = this.moved.copy(this.seg), before = s.start.clone();
    this.box.makeEmpty().expandByPoint(s.start).expandByPoint(s.end);
    this.box.min.addScalar(-RADIUS); this.box.max.addScalar(RADIUS);
    bvh.shapecast({
      intersectsBounds: b => b.intersectsBox(this.box),
      intersectsTriangle: tri => {
        const d = tri.closestPointToSegment(s, this.tri, this.cap);
        if (d < RADIUS) {
          const dir = this.cap.sub(this.tri).normalize();
          s.start.addScaledVector(dir, RADIUS - d);
          s.end.addScaledVector(dir, RADIUS - d);
        }
      },
    });
    const delta = s.start.clone().sub(before);
    this.onFloor = delta.y > Math.abs(dt * this.velocity.y * 0.25);
    const off = Math.max(0, delta.length() - 1e-5);
    delta.normalize().multiplyScalar(off);
    this.translate(delta);
    if (this.onFloor) this.velocity.y = 0;
    else if (off > 0) { const n = delta.clone().normalize(); this.velocity.addScaledVector(n, -n.dot(this.velocity)); }
  }
}
