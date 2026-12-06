import * as THREE from 'three';

// A wheel: tire, multi-spoke rim, brake disc and caliper. Axis along x, outer face toward +x,
// centred at the origin. d = tire diameter, w = tread width, rimD = rim diameter (m).

const ring = (r0: number, r1: number, y0: number, y1: number, n = 40) =>
  new THREE.LatheGeometry([new THREE.Vector2(r0, y0), new THREE.Vector2(r1, y0), new THREE.Vector2(r1, y1), new THREE.Vector2(r0, y1), new THREE.Vector2(r0, y0)], n);
const toX = (g: THREE.BufferGeometry) => g.rotateZ(-Math.PI / 2);

export function wheelParts(d: number, w: number, rimD: number, spokes = 10, twin = false) {
  const R = d / 2, hw = w / 2, rr = rimD / 2 + 0.008;
  const tire = new THREE.LatheGeometry([
    [rr, -hw + 0.012], [R - 0.04, -hw], [R - 0.01, -hw + 0.025], [R, -hw + 0.06], [R, hw - 0.06], [R - 0.01, hw - 0.025], [R - 0.04, hw], [rr, hw - 0.012], [rr, -hw + 0.012],
  ].map(([a, b]) => new THREE.Vector2(a, b)), 44);
  const rim: THREE.BufferGeometry[] = [
    toX(ring(rr - 0.022, rr - 0.004, -hw + 0.02, hw - 0.02)),       // barrel
    toX(ring(rr - 0.05, rr - 0.004, hw - 0.055, hw - 0.025)),        // outer lip
    toX(new THREE.CylinderGeometry(0.08, 0.085, 0.055, 24)).translate(hw - 0.07, 0, 0), // hub
    toX(new THREE.CylinderGeometry(0.035, 0.035, 0.012, 16)).translate(hw - 0.036, 0, 0),
  ];
  const n = spokes, len = rr - 0.045 - 0.075;
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2;
    for (const off of twin ? [-0.07, 0.07] : [0]) {
      const s = new THREE.BoxGeometry(0.03, len, twin ? 0.026 : 0.04);
      s.translate(0, 0.075 + len / 2, 0);
      s.rotateY(0);
      const g = s.rotateX(a + off);
      g.translate(hw - 0.065, 0, 0);
      rim.push(g);
    }
  }
  const metal: THREE.BufferGeometry[] = [
    toX(new THREE.CylinderGeometry(rr - 0.075, rr - 0.075, 0.03, 36)).translate(-0.01, 0, 0),   // brake disc
    toX(new THREE.CylinderGeometry(rr - 0.025, rr - 0.025, 0.012, 32)).translate(-hw + 0.04, 0, 0), // closes the inside
  ];
  const cal = new THREE.BoxGeometry(0.075, 0.11, 0.24);
  cal.translate(0.035, rr - 0.1, 0);
  cal.rotateX(-Math.PI * 0.3);
  metal.push(cal);
  return {tire: [tire], rim, metal};
}
