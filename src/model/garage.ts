import * as THREE from 'three';
import {boxMM, holeyPanel, Parts, rod, xf} from './geo.ts';
import {wheelParts} from './wheel.ts';
import {
  APRON_Z, BAY_W, BAYS, CASE_D, CLERESTORY, COUNTER_H, D, DOOR_H, DOOR_W, ENTRY, FT, GRADE, H, IN, PARAPET, ROOF,
  SKY_BAY, SKY_LINEAR, TRACK, W, WALL,
} from './layout.ts';

// The building and its fit-out: walls, roof with skylights, slab, apron and site, door tracks,
// EV chargers, ceiling lights, and the storage: a full-width cabinetry wall at the back (lockers,
// display case, detailing counter with sink, beverage fridge and TV, tool chest, tall cabinets,
// car-care shelving), a wheel and tire rack on the east wall, and the house entry with a drop zone
// and sport storage on the west wall. All static: it is baked once at load.

export type PlanItem = {x0: number; z0: number; x1: number; z1: number; kind: 'wall' | 'case' | 'glass' | 'stair'};

export class GarageBuilder {
  parts = new Parts();
  colliders: THREE.Box3[] = [];
  plan: PlanItem[] = [];
  lines: number[] = []; // floor joint linework, xyz pairs

  /** A box that is also a collider (and optionally drawn on the mini-map). */
  solid(key: string, x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, cell = 0, plan?: PlanItem['kind']) {
    this.parts.box(key, x0, y0, z0, x1, y1, z1, cell);
    this.colliders.push(new THREE.Box3(new THREE.Vector3(Math.min(x0, x1), Math.min(y0, y1), Math.min(z0, z1)), new THREE.Vector3(Math.max(x0, x1), Math.max(y0, y1), Math.max(z0, z1))));
    if (plan) this.plan.push({x0: Math.min(x0, x1), z0: Math.min(z0, z1), x1: Math.max(x0, x1), z1: Math.max(z0, z1), kind: plan});
  }
  box(key: string, x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, cell = 0) { this.parts.box(key, x0, y0, z0, x1, y1, z1, cell); }

  build() {
    this.shell();
    this.site();
    this.doorsAndFront();
    this.ceiling();
    this.backWall();
    this.eastWall();
    this.westWall();
    return this;
  }

  // ---- shell: walls, roof, skylights, slab ---------------------------------------------------
  private shell() {
    const top = H + ROOF + PARAPET, X = W / 2, C = 0.4;
    const P = this.parts;
    // Front (door) wall: door openings and a transom above each.
    const front: [number, number, number, number][] = [];
    for (const b of BAYS) { front.push([b - DOOR_W / 2, b + DOOR_W / 2, 0, DOOR_H], [b - DOOR_W / 2, b + DOOR_W / 2, 3.1, CLERESTORY.y1]); }
    P.add('wall', holeyPanel(-X - WALL, X + WALL, 0, top, front, C, (a0, a1, b0, b1) => boxMM(a0, b0, 0, a1, b1, WALL, C)));
    // Back wall: clerestory band above the cabinetry.
    const backHole: [number, number, number, number] = [-7.6, 7.6, 3.05, CLERESTORY.y1];
    P.add('wall', holeyPanel(-X - WALL, X + WALL, 0, top, [backHole], C, (a0, a1, b0, b1) => boxMM(a0, b0, -D - WALL, a1, b1, -D, C)));
    // Side walls: clerestory ribbons; the west wall also has the house entry door.
    const side = (x0: number, x1: number, holes: [number, number, number, number][]) =>
      P.add('wall', holeyPanel(-D, 0, 0, top, holes, C, (a0, a1, b0, b1) => boxMM(x0, b0, a0, x1, b1, a1, C)));
    const ribbon: [number, number, number, number] = [-9.6, -0.8, CLERESTORY.y0, CLERESTORY.y1];
    side(X, X + WALL, [ribbon]);
    side(-X - WALL, -X, [ribbon, [ENTRY.z - ENTRY.w / 2, ENTRY.z + ENTRY.w / 2, ENTRY.rise, ENTRY.rise + ENTRY.h]]);
    for (const [x0, z0, x1, z1] of [[-X - WALL, -D - WALL, X + WALL, -D], [-X - WALL, 0, X + WALL, WALL], [-X - WALL, -D, -X, 0], [X, -D, X + WALL, 0]])
      this.colliders.push(new THREE.Box3(new THREE.Vector3(x0, 0, z0), new THREE.Vector3(x1, top, z1)));
    this.plan.push({x0: -X - WALL, z0: -D - WALL, x1: X + WALL, z1: -D, kind: 'wall'}, {x0: -X - WALL, z0: -D, x1: -X, z1: ENTRY.z - ENTRY.w / 2, kind: 'wall'},
      {x0: -X - WALL, z0: ENTRY.z + ENTRY.w / 2, x1: -X, z1: 0, kind: 'wall'}, {x0: X, z0: -D, x1: X + WALL, z1: 0, kind: 'wall'});
    let px = -X - WALL;
    for (const b of BAYS) { this.plan.push({x0: px, z0: 0, x1: b - DOOR_W / 2, z1: WALL, kind: 'wall'}); this.plan.push({x0: b - DOOR_W / 2, z0: 0.12, x1: b + DOOR_W / 2, z1: 0.18, kind: 'glass'}); px = b + DOOR_W / 2; }
    this.plan.push({x0: px, z0: 0, x1: X + WALL, z1: WALL, kind: 'wall'});

    // Window glass and mullions.
    const g = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number) => P.box('glass', x0, y0, z0, x1, y1, z1);
    for (const b of BAYS) {
      g(b - DOOR_W / 2, 3.1, 0.14, b + DOOR_W / 2, CLERESTORY.y1, 0.16);
      for (const t of [-1 / 6, 1 / 6]) P.box('metal', b + t * DOOR_W - 0.025, 3.1, 0.12, b + t * DOOR_W + 0.025, CLERESTORY.y1, 0.18);
    }
    g(-7.6, 3.05, -D - 0.16, 7.6, CLERESTORY.y1, -D - 0.14);
    for (let x = -7.6 + 1.52; x < 7.6 - 0.1; x += 1.52) P.box('metal', x - 0.025, 3.05, -D - 0.18, x + 0.025, CLERESTORY.y1, -D - 0.12);
    for (const s of [-1, 1]) {
      const x = s * (X + 0.15);
      g(x - 0.01, CLERESTORY.y0, -9.6, x + 0.01, CLERESTORY.y1, -0.8);
      for (let z = -9.6 + 1.1; z < -0.9; z += 1.1) P.box('metal', x - 0.03, CLERESTORY.y0, z - 0.025, x + 0.03, CLERESTORY.y1, z + 0.025);
    }
    // Window sills and heads inside, a little proud, so the openings read as crisp reveals.
    for (const b of BAYS) P.box('wall', b - DOOR_W / 2, 3.07, -0.03, b + DOOR_W / 2, 3.1, 0.0);

    // Roof slab with skylight wells; curbs and glass on top.
    const holes: [number, number, number, number][] = BAYS.map(b => [b - SKY_BAY.w / 2, b + SKY_BAY.w / 2, SKY_BAY.z - SKY_BAY.d / 2, SKY_BAY.z + SKY_BAY.d / 2]);
    holes.push([SKY_LINEAR.x0, SKY_LINEAR.x1, SKY_LINEAR.z0, SKY_LINEAR.z1]);
    P.add('wall', holeyPanel(-X - WALL, X + WALL, -D - WALL, WALL, holes, C, (a0, a1, b0, b1) => boxMM(a0, H, b0, a1, H + ROOF, b1, C)));
    for (const [x0, x1, z0, z1] of holes) {
      const y0 = H + ROOF, y1 = y0 + 0.3, t = 0.1;
      P.box('wall', x0 - t, y0, z0 - t, x1 + t, y1, z0, 0.5); P.box('wall', x0 - t, y0, z1, x1 + t, y1, z1 + t, 0.5);
      P.box('wall', x0 - t, y0, z0, x0, y1, z1, 0.5); P.box('wall', x1, y0, z0, x1 + t, y1, z1, 0.5);
      g(x0 - t, y1, z0 - t, x1 + t, y1 + 0.02, z1 + t);
    }
    // Parapet coping.
    const cy = top, cw = WALL + 0.04;
    P.box('wall', -X - cw, cy, -D - cw, X + cw, cy + 0.05, -D + 0.02);
    P.box('wall', -X - cw, cy, -0.02, X + cw, cy + 0.05, cw);
    P.box('wall', -X - cw, cy, -D + 0.02, -X + 0.02, cy + 0.05, -0.02);
    P.box('wall', X - 0.02, cy, -D + 0.02, X + cw, cy + 0.05, -0.02);

    // Slab (polished concrete), with a trench drain across the doors and saw-cut joints on the bay lines.
    this.solid('floor', -X - WALL, -0.3, -D - WALL, X + WALL, 0, WALL, 0.4);
    P.box('metal', -X + 0.3, 0, -0.5, X - 0.3, 0.004, -0.34);
    for (let x = -X + 0.3 + 0.1; x < X - 0.3; x += 0.1) P.box('wall', x, 0.004, -0.49, x + 0.012, 0.006, -0.35);
    for (const x of [-2 * BAY_W, -BAY_W, 0, BAY_W, 2 * BAY_W]) this.lines.push(x, 0.002, -D, x, 0.002, -0.5);
    this.lines.push(-X, 0.002, -7.9, X, 0.002, -7.9);
  }

  // ---- site: ground, apron, trees --------------------------------------------------------------
  private site() {
    this.solid('ground', -45, GRADE - 0.4, -45, 45, GRADE, 45, 2.5);
    this.solid('apron', -W / 2 - WALL, GRADE - 0.05, WALL, W / 2 + WALL, -0.012, 14.5, 0.8);
    for (let z = WALL + 3.6; z < 14.5; z += 3.6) this.lines.push(-W / 2 - WALL, -0.01, z, W / 2 + WALL, -0.01, z);
    for (const x of [-2 * BAY_W, 0, 2 * BAY_W]) this.lines.push(x, -0.01, WALL, x, -0.01, 14.5);
    // A low planter wall either side of the apron, and three trees for scale.
    for (const s of [-1, 1]) this.solid('wall', s * (W / 2 + WALL) - (s > 0 ? 0 : 0.3), GRADE, WALL + 1.5, s * (W / 2 + WALL) + (s > 0 ? 0.3 : 0), 0.45, 14.5, 0.5);
    const tree = (x: number, z: number, h: number, r: number) => {
      this.parts.add('ground', rod({x, y: GRADE, z}, {x, y: GRADE + h * 0.55, z}, 0.12, 10));
      const rng = mulberry(Math.round(x * 100 + z));
      for (let i = 0; i < 9; i++) {
        const a = rng() * Math.PI * 2, d = rng() * r * 0.6, s = r * (0.45 + rng() * 0.35);
        const ball = new THREE.IcosahedronGeometry(1, 1);
        xf(ball, {p: [x + Math.cos(a) * d, GRADE + h * (0.55 + rng() * 0.4), z + Math.sin(a) * d], s: [s, s * 0.85, s]});
        this.parts.add('leaf', ball);
      }
    };
    tree(-15.5, 6, 6.5, 2.4); tree(14.5, 9.5, 5.5, 2.1); tree(-14, -16, 7, 2.6); tree(12, -15, 6, 2.2);
  }

  // ---- front wall inside: door tracks, openers, EV chargers ----------------------------------
  private doorsAndFront() {
    const P = this.parts, {vertical: Hv, radius: r, z: tz} = TRACK;
    for (const b of BAYS) {
      for (const s of [-1, 1]) {
        const x0 = b + s * (DOOR_W / 2 + 0.01), x1 = b + s * (DOOR_W / 2 + 0.05);
        P.box('metal', Math.min(x0, x1), 0, tz - 0.05, Math.max(x0, x1), Hv, tz + 0.02);
        for (let i = 0; i < 6; i++) {
          const a0 = (i / 6) * Math.PI / 2, a1 = ((i + 1) / 6) * Math.PI / 2;
          const y = Hv + r * Math.sin((a0 + a1) / 2), z = tz - r * (1 - Math.cos((a0 + a1) / 2));
          P.add('metal', xf(boxMM(-0.02, -0.035, -r * (a1 - a0) / 2 - 0.004, 0.02, 0.035, r * (a1 - a0) / 2 + 0.004), {p: [(x0 + x1) / 2, y, z], r: [-(a0 + a1) / 2, 0, 0]}));
        }
        P.box('metal', Math.min(x0, x1), Hv + r - 0.035, -1.75, Math.max(x0, x1), Hv + r + 0.035, tz - r);
        P.add('metal', rod({x: (x0 + x1) / 2, y: Hv + r, z: -1.6}, {x: (x0 + x1) / 2, y: H, z: -1.6}, 0.012, 6));
      }
      // Jackshaft opener beside the door head, and a wall-mounted EV charger with a coiled cable.
      const ox = b + DOOR_W / 2 + 0.24;
      P.box('metal', ox - 0.12, 3.62, -0.24, ox + 0.12, 3.92, 0);
      P.add('metal', rod({x: b - DOOR_W / 2, y: 3.78, z: -0.12}, {x: ox, y: 3.78, z: -0.12}, 0.016, 8));
    }
    const chargers = [-W / 2 + 0.65, BAYS[0] + BAY_W / 2, BAYS[2] + BAY_W / 2, W / 2 - 0.65];
    for (const x of chargers) {
      this.solid('case', x - 0.17, 1.05, -0.14, x + 0.17, 1.5, 0, 0);
      this.box('led', x - 0.1, 1.42, -0.145, x + 0.1, 1.43, -0.14);
      this.box('metal', x - 0.06, 1.12, -0.18, x + 0.06, 1.24, -0.14);
      const coil = new THREE.TorusGeometry(0.16, 0.014, 6, 28);
      xf(coil, {p: [x, 0.86, -0.06]});
      this.parts.add('rubber', coil);
      this.parts.add('rubber', rod({x, y: 1.05, z: -0.07}, {x, y: 1.02, z: -0.06}, 0.014, 6));
    }
    // Sconces on the outside piers.
    for (const x of [-W / 2 + 0.65, BAYS[0] + BAY_W / 2, BAYS[1] + BAY_W / 2, BAYS[2] + BAY_W / 2, W / 2 - 0.65]) {
      this.box('metal', x - 0.07, 2.35, WALL, x + 0.07, 2.75, WALL + 0.1);
      this.box('led', x - 0.05, 2.33, WALL + 0.02, x + 0.05, 2.35, WALL + 0.08);
    }
  }

  // ---- ceiling: linear LED fixtures between the lifts and along the aisle ---------------------
  private ceiling() {
    const xs = [-W / 2 + 0.65, -BAY_W, 0, BAY_W, W / 2 - 0.65];
    for (const x of xs) {
      this.box('metal', x - 0.06, H - 0.07, -7.5, x + 0.06, H, -0.9);
      this.box('led', x - 0.045, H - 0.075, -7.45, x + 0.045, H - 0.07, -0.95);
    }
    this.box('metal', -7.2, H - 0.07, -8.06, 7.2, H, -7.94);
    this.box('led', -7.15, H - 0.075, -8.045, 7.15, H - 0.07, -7.955);
    // Mini-split head high on the east wall, and a ceiling-hung air / power reel over each lift gap.
    this.box('case', W / 2 - 0.25, 2.9, -5.1, W / 2, 3.22, -4.0);
    for (const x of [-BAY_W, 0, BAY_W]) {
      const g = new THREE.CylinderGeometry(0.2, 0.2, 0.14, 24);
      xf(g, {p: [x, H - 0.25, -7.75], r: [0, 0, Math.PI / 2]});
      this.parts.add('metal', g);
      this.parts.add('metal', rod({x, y: H - 0.1, z: -7.75}, {x, y: H, z: -7.75}, 0.02, 6));
    }
  }

  // ---- cabinetry helpers -----------------------------------------------------------------------
  /** Closed cabinet against the back wall: carcass, toe kick, door slabs with reveals, bar handles. */
  private cab(x0: number, x1: number, y0: number, y1: number, depth: number, doors: number, opt: {toe?: boolean; handle?: 'v' | 'h' | 'none'; drawers?: number[]} = {}) {
    const zb = -D, zf = zb + depth, toe = opt.toe ? 0.1 : 0;
    if (toe) this.solid('case', x0 + 0.02, y0, zb, x1 - 0.02, y0 + toe, zf - 0.07, 0, 'case');
    this.solid('case', x0, y0 + toe, zb, x1, y1, zf - 0.02, 0.4, toe ? undefined : 'case');
    const w = (x1 - x0) / doors, gap = 0.004;
    for (let i = 0; i < doors; i++) {
      const a = x0 + i * w + gap, b = x0 + (i + 1) * w - gap;
      const rows = opt.drawers ?? [1];
      const total = rows.reduce((s, r) => s + r, 0);
      let yy = y0 + toe;
      for (const r of rows) {
        const hgt = (y1 - y0 - toe) * r / total;
        this.box('case', a, yy + gap, zf - 0.02, b, yy + hgt - gap, zf, 0.4);
        if (opt.handle !== 'none') {
          if (rows.length > 1 || opt.handle === 'h') this.box('metal', (a + b) / 2 - Math.min(0.2, (b - a) * 0.35), yy + hgt - 0.05, zf, (a + b) / 2 + Math.min(0.2, (b - a) * 0.35), yy + hgt - 0.035, zf + 0.025);
          else {
            const hx = i % 2 === 0 ? b - 0.05 : a + 0.04, hy0 = y1 - y0 > 1.5 ? 0.85 : Math.max(y0 + toe + 0.05, y1 - 0.45), hy1 = Math.min(y1 - 0.05, hy0 + (y1 - y0 > 1.5 ? 0.6 : 0.3));
            this.box('metal', hx, hy0, zf, hx + 0.012, hy1, zf + 0.025);
          }
        }
        yy += hgt;
      }
    }
  }

  // ---- back wall: the storage and detailing wall ------------------------------------------------
  private backWall() {
    const zb = -D, P = this.parts;
    // A. Lockers, full height.
    this.cab(-7.0, -5.2, 0, 2.44, CASE_D, 3, {toe: true});
    // B. Display case: glass doors, lit shelves and a row of helmets.
    {
      const x0 = -5.2, x1 = -4.0, zf = zb + CASE_D;
      this.solid('case', x0, 0, zb, x1, 0.1, zf - 0.07, 0, 'case');
      this.box('case', x0, 0.1, zb, x1, 0.14, zf);
      this.box('case', x0, 2.4, zb, x1, 2.44, zf);
      this.box('case', x0, 0.14, zb, x0 + 0.02, 2.4, zf); this.box('case', x1 - 0.02, 0.14, zb, x1, 2.4, zf);
      this.box('case', x0 + 0.02, 0.14, zb, x1 - 0.02, 2.4, zb + 0.02);
      for (const y of [0.62, 1.12, 1.62, 2.1]) {
        this.box('case', x0 + 0.02, y, zb + 0.02, x1 - 0.02, y + 0.025, zf - 0.03);
        this.box('led', x0 + 0.05, y - 0.006, zb + 0.06, x1 - 0.05, y, zb + 0.08);
      }
      for (const y of [1.145, 1.645]) for (const x of [x0 + 0.3, x0 + 0.9]) {
        const helm = new THREE.SphereGeometry(0.14, 20, 14);
        xf(helm, {p: [x, y + 0.15, zb + 0.32], s: [1, 1.05, 1.15]});
        P.add('case', helm);
        P.add('screen', xf(new THREE.SphereGeometry(0.1, 16, 8, -0.9, 1.8, 1.1, 0.7), {p: [x, y + 0.16, zb + 0.35], s: [1.25, 1.2, 1.4]}));
      }
      for (const [a, b] of [[x0 + 0.02, (x0 + x1) / 2 - 0.002], [(x0 + x1) / 2 + 0.002, x1 - 0.02]]) {
        this.box('case', a, 0.14, zf - 0.025, b, 0.18, zf); this.box('case', a, 2.36, zf - 0.025, b, 2.4, zf);
        this.box('case', a, 0.18, zf - 0.025, a + 0.03, 2.36, zf); this.box('case', b - 0.03, 0.18, zf - 0.025, b, 2.36, zf);
        this.box('glass', a + 0.03, 0.18, zf - 0.015, b - 0.03, 2.36, zf - 0.01);
      }
      this.colliders.push(new THREE.Box3(new THREE.Vector3(x0, 0, zb), new THREE.Vector3(x1, 2.44, zf)));
    }
    // C. Detailing counter: drawer bank, sink, beverage fridge, stone top, slatwall, TV, uppers.
    {
      const x0 = -4.0, x1 = 2.0, zf = zb + CASE_D;
      this.cab(-4.0, -3.4, 0, COUNTER_H - 0.038, CASE_D, 1, {toe: true, drawers: [1, 1.3, 1.7]});
      this.cab(-3.4, -2.6, 0, COUNTER_H - 0.038, CASE_D, 2, {toe: true});
      this.cab(-2.6, 1.4, 0, COUNTER_H - 0.038, CASE_D, 6, {toe: true, drawers: [0.8, 1, 1.2, 1.4]});
      // Beverage fridge: glass door, lit shelves.
      this.solid('case', 1.4, 0, zb, 2.0, 0.1, zf - 0.07, 0, 'case');
      this.box('case', 1.4, 0.1, zb, 2.0, 0.13, zf); this.box('case', 1.4, 0.13, zb, 1.42, COUNTER_H - 0.038, zf);
      this.box('case', 1.98, 0.13, zb, 2.0, COUNTER_H - 0.038, zf); this.box('case', 1.42, 0.13, zb, 1.98, COUNTER_H - 0.038, zb + 0.02);
      for (const y of [0.35, 0.58]) {
        this.box('metal', 1.42, y, zb + 0.02, 1.98, y + 0.01, zf - 0.05);
        for (let i = 0; i < 6; i++) P.add('screen', xf(new THREE.CylinderGeometry(0.035, 0.035, 0.18, 10).rotateX(Math.PI / 2), {p: [1.48 + i * 0.09, y + 0.045, zb + 0.3]}));
      }
      this.box('metal', 1.42, 0.13, zf - 0.03, 1.98, 0.17, zf); this.box('metal', 1.42, COUNTER_H - 0.08, zf - 0.03, 1.98, COUNTER_H - 0.038, zf);
      this.box('glass', 1.44, 0.17, zf - 0.02, 1.96, COUNTER_H - 0.08, zf - 0.015);
      this.box('metal', 1.93, 0.3, zf, 1.945, 0.7, zf + 0.03);
      this.colliders.push(new THREE.Box3(new THREE.Vector3(1.4, 0, zb), new THREE.Vector3(2.0, COUNTER_H, zf)));
      // Stone top with an undermount sink.
      const sink: [number, number, number, number] = [-3.32, -2.68, zb + 0.14, zb + 0.52];
      P.add('stone', holeyPanel(x0 - 0.02, x1 + 0.02, zb, zf + 0.03, [sink], 0.4, (a0, a1, b0, b1) => boxMM(a0, COUNTER_H - 0.038, b0, a1, COUNTER_H, b1, 0.4)));
      this.colliders.push(new THREE.Box3(new THREE.Vector3(x0, 0, zb), new THREE.Vector3(x1, COUNTER_H, zf)));
      this.plan.push({x0, z0: zb, x1, z1: zf, kind: 'case'});
      const by = COUNTER_H - 0.25;
      this.box('stone', sink[0], by, sink[2], sink[1], by + 0.02, sink[3]);
      this.box('stone', sink[0] - 0.02, by, sink[2] - 0.02, sink[1] + 0.02, COUNTER_H - 0.038, sink[2]);
      this.box('stone', sink[0] - 0.02, by, sink[3], sink[1] + 0.02, COUNTER_H - 0.038, sink[3] + 0.02);
      this.box('stone', sink[0] - 0.02, by, sink[2], sink[0], COUNTER_H - 0.038, sink[3]);
      this.box('stone', sink[1], by, sink[2], sink[1] + 0.02, COUNTER_H - 0.038, sink[3]);
      const fx = -3.0;
      P.add('metal', rod({x: fx, y: COUNTER_H, z: zb + 0.07}, {x: fx, y: COUNTER_H + 0.42, z: zb + 0.07}, 0.016, 10));
      P.add('metal', xf(new THREE.TorusGeometry(0.12, 0.016, 8, 16, Math.PI), {p: [fx, COUNTER_H + 0.42, zb + 0.19], r: [0, Math.PI / 2, 0]}));
      P.add('metal', rod({x: fx, y: COUNTER_H + 0.42, z: zb + 0.31}, {x: fx, y: COUNTER_H + 0.33, z: zb + 0.31}, 0.014, 8));
      // Slatwall behind the counter: 3" slats.
      for (let y = COUNTER_H + 0.01; y < 2.44 - 0.07; y += 0.0762) this.box('case', x0, y, zb, x1, y + 0.066, zb + 0.016);
      // Upper cabinets with under-cabinet light, either side of the TV.
      for (const [a, b, n] of [[-4.0, -1.62, 4], [0.42, 2.0, 3]] as const) {
        this.box('case', a, 1.48, zb, b, 2.44, zb + 0.36, 0.4);
        const w = (b - a) / n;
        for (let i = 0; i < n; i++) {
          this.box('case', a + i * w + 0.003, 1.483, zb + 0.36, a + (i + 1) * w - 0.003, 2.437, zb + 0.38, 0.4);
          const hx = i % 2 ? a + i * w + 0.05 : a + (i + 1) * w - 0.06;
          this.box('metal', hx, 1.52, zb + 0.38, hx + 0.012, 1.78, zb + 0.4);
        }
        this.box('led', a + 0.03, 1.474, zb + 0.24, b - 0.03, 1.48, zb + 0.27);
      }
      // 75" display.
      this.box('metal', -1.47, 1.36, zb + 0.016, 0.27, 2.34, zb + 0.06);
      this.box('screen', -1.45, 1.38, zb + 0.06, 0.25, 2.32, zb + 0.065);
      // Torque wrenches and hand tools on the slats under it.
      for (let i = 0; i < 11; i++) {
        const x = -1.42 + i * 0.15, len = 0.18 + i * 0.012;
        this.box('metal', x - 0.009, 1.28 - len, zb + 0.02, x + 0.009, 1.28, zb + 0.04);
        P.add('metal', xf(new THREE.TorusGeometry(0.024, 0.008, 6, 12), {p: [x, 1.28 - len - 0.02, zb + 0.03]}));
      }
    }
    // D. Rolling tool chest with a top box, and a slatwall with air and water hose reels above.
    {
      const x0 = 2.25, x1 = 3.75, zb2 = zb + 0.05, zf = zb2 + 0.6;
      this.solid('metal', x0, 0.1, zb2, x1, 1.02, zf, 0, 'case');
      for (const x of [x0 + 0.07, x1 - 0.07]) for (const z of [zb2 + 0.07, zf - 0.07]) P.add('rubber', xf(new THREE.CylinderGeometry(0.05, 0.05, 0.04, 14).rotateZ(Math.PI / 2), {p: [x, 0.05, z]}));
      const rows = [0.16, 0.16, 0.16, 0.2, 0.24];
      let y = 0.12;
      for (const r of rows) { this.box('case', x0 + 0.02, y + 0.004, zf, x1 - 0.02, y + r - 0.004, zf + 0.012); this.box('metal', x0 + 0.1, y + r - 0.045, zf + 0.012, x1 - 0.1, y + r - 0.032, zf + 0.035); y += r; }
      this.box('stone', x0 - 0.02, 1.02, zb2 - 0.01, x1 + 0.02, 1.05, zf + 0.02);
      this.solid('metal', x0 + 0.05, 1.05, zb2 + 0.05, x1 - 0.05, 1.47, zf - 0.08, 0);
      for (const yy of [1.1, 1.2, 1.3]) this.box('case', x0 + 0.07, yy, zf - 0.08, x1 - 0.07, yy + 0.085, zf - 0.068);
      for (let yy = 1.62; yy < 2.44 - 0.07; yy += 0.0762) this.box('case', 2.1, yy, zb, 3.9, yy + 0.066, zb + 0.016);
      for (const [cx, rr] of [[2.55, 0.26], [3.35, 0.21]] as const) {
        P.add('metal', xf(new THREE.CylinderGeometry(rr, rr, 0.03, 28).rotateX(Math.PI / 2), {p: [cx, 2.02, zb + 0.05]}));
        P.add('rubber', xf(new THREE.TorusGeometry(rr * 0.72, rr * 0.22, 8, 28), {p: [cx, 2.02, zb + 0.13], s: [1, 1, 0.9]}));
        P.add('metal', xf(new THREE.CylinderGeometry(rr, rr, 0.03, 28).rotateX(Math.PI / 2), {p: [cx, 2.02, zb + 0.22]}));
      }
    }
    // E. Tall cabinets.
    this.cab(4.0, 6.4, 0, 2.44, CASE_D, 4, {toe: true});
    // F. Car-care shelving: open shelves with bottles, towels and a pressure washer below.
    {
      const x0 = 6.6, x1 = W / 2, zf = zb + 0.45;
      this.box('case', x0, 0, zb, x0 + 0.025, 2.44, zf); this.box('case', x1 - 0.02, 0, zb, x1, 2.44, zf);
      this.box('case', x0, 0, zb, x1, 2.44, zb + 0.02, 0.4);
      this.colliders.push(new THREE.Box3(new THREE.Vector3(x0, 0, zb), new THREE.Vector3(x1, 2.44, zf)));
      this.plan.push({x0, z0: zb, x1, z1: zf, kind: 'case'});
      const rng = mulberry(7);
      for (const y of [0.55, 1.0, 1.45, 1.9, 2.4]) {
        this.box('case', x0, y - 0.025, zb, x1, y, zf);
        if (y > 2.3) continue;
        let x = x0 + 0.08;
        while (x < x1 - 0.12) {
          if (rng() < 0.3) { const w = 0.3; if (x + w > x1 - 0.05) break; this.box('case', x, y, zb + 0.06, x + w, y + 0.07 + rng() * 0.05, zb + 0.38); x += w + 0.04; continue; }
          const r = 0.03 + rng() * 0.02, h = 0.16 + rng() * 0.12;
          P.add('screen', xf(new THREE.CylinderGeometry(r, r, h, 10), {p: [x + r, y + h / 2, zb + 0.2 + rng() * 0.12]}));
          P.add('screen', xf(new THREE.CylinderGeometry(r * 0.4, r * 0.4, 0.04, 8), {p: [x + r, y + h + 0.02, zb + 0.2]}));
          x += r * 2 + 0.03;
        }
      }
      this.box('metal', x0 + 0.2, 0, zb + 0.08, x0 + 0.65, 0.42, zb + 0.4);
      P.add('rubber', xf(new THREE.TorusGeometry(0.12, 0.03, 8, 20), {p: [x0 + 0.95, 0.2, zb + 0.24], r: [0, Math.PI / 2, 0]}));
    }
    // Fascia over the run of cabinets, with a cove light washing the wall above.
    this.box('case', -7.0, 2.44, zb, W / 2, 2.52, zb + CASE_D);
    this.box('led', -6.95, 2.52, zb + CASE_D - 0.05, W / 2 - 0.05, 2.525, zb + CASE_D - 0.02);
    this.plan.push({x0: -7.0, z0: zb, x1: -4.0, z1: zb + CASE_D, kind: 'case'}, {x0: 4.0, z0: zb, x1: 6.4, z1: zb + CASE_D, kind: 'case'}, {x0: 2.25, z0: zb + 0.05, x1: 3.75, z1: zb + 0.65, kind: 'case'});
  }

  // ---- east wall: wheel and tire rack, battery tenders, panel ----------------------------------
  private eastWall() {
    const X = W / 2, P = this.parts;
    const z0 = -1.4, z1 = -5.7;
    for (const z of [z0 - 0.04, z1 + 0.04]) this.solid('metal', X - 0.42, 0, z - 0.03, X - 0.02, 2.1, z + 0.03, 0);
    for (const y of [0.04, 0.92]) for (const xx of [X - 0.36, X - 0.12]) P.add('metal', rod({x: xx, y, z: z0}, {x: xx, y, z: z1}, 0.022, 8));
    this.colliders.push(new THREE.Box3(new THREE.Vector3(X - 0.45, 0, z1), new THREE.Vector3(X, 2.1, z0)));
    this.plan.push({x0: X - 0.42, z0: z1, x1: X, z1: z0, kind: 'case'});
    const w = wheelParts(0.7, 0.3, 0.533, 10);
    for (const yb of [0.04, 0.92]) for (let i = 0; i < 5; i++) {
      const z = z0 - 0.47 - i * 0.84;
      for (const [k, list] of Object.entries(w)) for (const g of list) P.add(k === 'tire' ? 'rubber' : k === 'rim' ? 'case' : 'metal', xf(g.clone(), {p: [X - 0.24, yb + 0.35 + 0.02, z], r: [0, Math.PI, 0]}));
    }
    // Battery tender board, fire extinguisher, electrical panel.
    this.box('case', X - 0.03, 0.95, -8.0, X, 1.75, -6.2);
    for (let i = 0; i < 4; i++) {
      const z = -7.85 + i * 0.44;
      this.box('metal', X - 0.09, 1.3, z, X - 0.03, 1.45, z + 0.12);
      P.add('rubber', xf(new THREE.TorusGeometry(0.07, 0.008, 6, 16), {p: [X - 0.06, 1.12, z + 0.06], r: [0, Math.PI / 2, 0]}));
    }
    P.add('case', xf(new THREE.CylinderGeometry(0.08, 0.08, 0.48, 16), {p: [X - 0.12, 0.62, -8.4]}));
    this.box('metal', X - 0.05, 0.86, -8.43, X - 0.02, 0.92, -8.37);
    this.solid('case', X - 0.14, 1.15, -9.6, X, 2.1, -9.05, 0);
  }

  // ---- west wall: house entry, drop zone, sport storage -----------------------------------------
  private westWall() {
    const X = -W / 2, P = this.parts, E = ENTRY;
    const zA = E.z - 0.85, zB = E.z + 0.85, L = X + E.landing;
    this.solid('case', X, 0, zA, L, E.rise, zB, 0.4, 'stair');
    this.solid('case', L, 0, zA, L + 0.28, E.rise * 2 / 3, zB, 0.4, 'stair');
    this.solid('case', L + 0.28, 0, zA, L + 0.56, E.rise / 3, zB, 0.4, 'stair');
    // Handrails both sides of the stair.
    for (const z of [zA + 0.05, zB - 0.05]) {
      P.add('metal', rod({x: X + 0.1, y: E.rise + 0.86, z}, {x: L + 0.56, y: 0.86, z}, 0.022, 10));
      for (const [x, y] of [[X + 0.15, E.rise], [L, E.rise], [L + 0.5, E.rise / 3]]) P.add('metal', rod({x, y, z}, {x, y: y + 0.86 - (x - X - 0.15) * 0.0, z}, 0.016, 8));
    }
    // Door: slab, casing and lever.
    this.box('case', X - 0.16, E.rise, E.z - E.w / 2, X - 0.12, E.rise + E.h, E.z + E.w / 2);
    for (const [a, b] of [[E.z - E.w / 2 - 0.08, E.z - E.w / 2], [E.z + E.w / 2, E.z + E.w / 2 + 0.08]]) this.box('case', X, E.rise, a, X + 0.02, E.rise + E.h + 0.08, b);
    this.box('case', X, E.rise + E.h, E.z - E.w / 2, X + 0.02, E.rise + E.h + 0.08, E.z + E.w / 2);
    P.add('metal', rod({x: X - 0.12, y: E.rise + 1.0, z: E.z + 0.33}, {x: X - 0.05, y: E.rise + 1.0, z: E.z + 0.33}, 0.01, 8));
    P.add('metal', rod({x: X - 0.05, y: E.rise + 1.0, z: E.z + 0.33}, {x: X - 0.05, y: E.rise + 1.0, z: E.z + 0.2}, 0.01, 8));
    this.colliders.push(new THREE.Box3(new THREE.Vector3(X - 0.3, E.rise, E.z - E.w / 2), new THREE.Vector3(X, E.rise + E.h, E.z + E.w / 2)));
    // Drop zone: bench with cubbies, back panel, hooks, shelf with baskets.
    const z0 = -7.45, z1 = -5.25;
    this.solid('case', X, 0, z0, X + 0.45, 0.46, z1, 0, 'case');
    for (let i = 1; i < 4; i++) this.box('case', X + 0.43, 0.06, z0 + (z1 - z0) * i / 4 - 0.01, X + 0.45, 0.4, z0 + (z1 - z0) * i / 4 + 0.01);
    this.box('case', X, 0.46, z0, X + 0.025, 2.1, z1, 0.4);
    for (let i = 0; i < 6; i++) {
      const z = z0 + 0.2 + i * (z1 - z0 - 0.4) / 5;
      P.add('metal', rod({x: X + 0.025, y: 1.62, z}, {x: X + 0.11, y: 1.66, z}, 0.009, 6));
    }
    this.box('case', X, 2.1, z0, X + 0.36, 2.14, z1);
    for (let i = 0; i < 4; i++) { const z = z0 + 0.08 + i * 0.53; this.box('case', X + 0.04, 2.14, z, X + 0.33, 2.38, z + 0.45); }
    // Sport storage: slatwall, a road bike on wall hooks, two golf bags.
    for (let y = 0.6; y < 2.4; y += 0.0762) this.box('case', X, y, -4.85, X + 0.016, y + 0.066, -1.15);
    const bike = (zc: number, y: number) => {
      for (const dz of [-0.52, 0.52]) {
        P.add('rubber', xf(new THREE.TorusGeometry(0.33, 0.016, 8, 40), {p: [X + 0.18, y, zc + dz], r: [0, Math.PI / 2, 0]}));
        P.add('metal', xf(new THREE.TorusGeometry(0.31, 0.006, 6, 40), {p: [X + 0.18, y, zc + dz], r: [0, Math.PI / 2, 0]}));
        P.add('metal', rod({x: X + 0.18, y: y + 0.3, z: zc + dz}, {x: X + 0.18, y: y - 0.3, z: zc + dz}, 0.004, 4));
      }
      const pts = {bb: [zc + 0.02, y - 0.06], st: [zc - 0.12, y + 0.42], ht: [zc + 0.4, y + 0.38], rw: [zc - 0.52, y], fw: [zc + 0.52, y]};
      const seg = (a: number[], b: number[], r = 0.016) => P.add('metal', rod({x: X + 0.18, y: a[1], z: a[0]}, {x: X + 0.18, y: b[1], z: b[0]}, r, 8));
      seg(pts.bb, pts.st); seg(pts.st, pts.ht); seg(pts.bb, pts.ht, 0.02); seg(pts.bb, pts.rw, 0.01); seg(pts.st, pts.rw, 0.01); seg(pts.ht, pts.fw, 0.014);
      seg(pts.st, [zc - 0.16, y + 0.5], 0.012); this.box('case', X + 0.15, y + 0.5, zc - 0.26, X + 0.21, y + 0.53, zc - 0.06);
      seg(pts.ht, [zc + 0.43, y + 0.48], 0.014);
      P.add('metal', xf(new THREE.TorusGeometry(0.09, 0.011, 6, 16, Math.PI), {p: [X + 0.18, y + 0.46, zc + 0.5], r: [0, Math.PI / 2, -Math.PI / 2]}));
      for (const dz of [-0.35, 0.35]) P.add('metal', rod({x: X + 0.016, y: y + 0.36, z: zc + dz}, {x: X + 0.2, y: y + 0.36, z: zc + dz}, 0.008, 6));
    };
    bike(-3.0, 1.75);
    for (const z of [-1.55, -1.95]) {
      P.add('case', xf(new THREE.CylinderGeometry(0.14, 0.16, 0.92, 18), {p: [X + 0.24, 0.48, z], r: [0, 0, -0.12]}));
      P.add('case', xf(new THREE.CylinderGeometry(0.15, 0.15, 0.06, 18), {p: [X + 0.3, 0.97, z], r: [0, 0, -0.12]}));
      for (let i = 0; i < 6; i++) P.add('metal', rod({x: X + 0.3 + (i % 3 - 1) * 0.06, y: 0.98, z: z + (i < 3 ? -0.05 : 0.05)}, {x: X + 0.32 + (i % 3 - 1) * 0.08, y: 1.18 + (i % 2) * 0.05, z: z + (i < 3 ? -0.06 : 0.06)}, 0.009, 5));
    }
    this.colliders.push(new THREE.Box3(new THREE.Vector3(X, 0, -2.15), new THREE.Vector3(X + 0.45, 1.2, -1.35)));
    void FT; void IN; void APRON_Z;
  }
}

/** Small deterministic random generator, so the shelves and trees come out the same every time. */
export function mulberry(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
