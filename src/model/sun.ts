import * as THREE from 'three';

// Sun position (Cooper's declination, local solar time) for a site at `lat` degrees north, in the
// garage's frame: +z is the direction the garage doors face, given as a compass bearing.

export const FACING = {N: 0, E: 90, S: 180, W: 270} as const;
export type Facing = keyof typeof FACING;
export const DAYS = {dec: {label: 'Dec 21', n: 355}, mar: {label: 'Mar 20', n: 79}, jun: {label: 'Jun 21', n: 172}} as const;
export type Day = keyof typeof DAYS;

export function sunPosition(lat: number, day: number, hour: number, facing: number) {
  const r = Math.PI / 180;
  const decl = 23.44 * Math.sin(r * (360 / 365) * (284 + day));
  const ha = 15 * (hour - 12);
  const sinAlt = Math.sin(r * lat) * Math.sin(r * decl) + Math.cos(r * lat) * Math.cos(r * decl) * Math.cos(r * ha);
  const alt = Math.asin(THREE.MathUtils.clamp(sinAlt, -1, 1));
  let az = Math.acos(THREE.MathUtils.clamp((Math.sin(r * decl) - Math.sin(alt) * Math.sin(r * lat)) / (Math.cos(alt) * Math.cos(r * lat)), -1, 1)) / r;
  if (ha > 0) az = 360 - az; // afternoon: west of south
  // Bearing az (from north, clockwise) into the garage frame: +z faces `facing`, +x is 90 deg clockwise of it... seen from outside looking at the doors, +x is on your right.
  const rel = r * (az - facing);
  const dir = new THREE.Vector3(-Math.sin(rel) * Math.cos(alt), Math.sin(alt), Math.cos(rel) * Math.cos(alt));
  return {dir, alt: alt / r, az};
}

export const hourLabel = (h: number) => {
  const hh = Math.floor(h), mm = Math.round((h - hh) * 60);
  const ap = hh >= 12 ? 'pm' : 'am', h12 = ((hh + 11) % 12) + 1;
  return `${h12}:${String(mm).padStart(2, '0')} ${ap}`;
};
