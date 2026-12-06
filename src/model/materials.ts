import * as THREE from 'three';

// White clay, as on the Mesa Townhomes site (clay #f4f2ec, glass #bcd3d0 at 35%, LED #fff3e0),
// with a few near-white tones so parts read apart. The Mesa model's light is baked in Blender;
// this one is baked in the browser (bake.ts) into two per-vertex values that scale the indirect
// light here: aSky, the share of sky reaching the point (through glass, after interreflection),
// and aSun, the sunlight bounced onto it from sunlit surfaces. Moving parts (cars, lifts, doors)
// take one value per object instead (uSky / uSun), measured at the object from the same bake.

export const shared = {
  uBake: {value: 1},                                  // 0 = live light only, 1 = baked daylight
  uSunCol: {value: new THREE.Color(0, 0, 0)},         // sun colour x intensity, for the bounce
  clip: new THREE.Plane(new THREE.Vector3(0, -1, 0), 1000),
};

export const TONES = {
  clay: 0xf4f2ec,
  wall: 0xf4f2ec,
  floor: 0xe7e4dc,
  ground: 0xe3e0d8,
  apron: 0xebe8e1,
  case: 0xf7f5f0,
  stone: 0xe9e6e0,
  metal: 0xdedbd4,
  rubber: 0xb5b1aa,
  glass: 0xbcd3d0,
  led: 0xfff3e0,
  screen: 0xa9b0ad,
  car: 0xf3f1ec,
  carGlass: 0xa6b6b7,
  carDark: 0xc6c3bc,
  rim: 0xe6e4df,
  leather: 0xe8e1d5,
  rug: 0xeae6dd,
};

type ClayOpts = {color?: THREE.ColorRepresentation; rough?: number; metal?: number; attr?: boolean; vertexColors?: boolean; side?: THREE.Side};

export type ClayMaterial = THREE.MeshStandardMaterial & {userData: {sky: {value: number}; sun: {value: number}}};

export function clay(o: ClayOpts = {}): ClayMaterial {
  const m = new THREE.MeshStandardMaterial({
    color: o.color ?? TONES.clay, roughness: o.rough ?? 0.92, metalness: o.metal ?? 0,
    vertexColors: !!o.vertexColors, clippingPlanes: [shared.clip], side: o.side ?? THREE.FrontSide,
  }) as ClayMaterial;
  m.userData.sky = {value: 1};
  m.userData.sun = {value: 0};
  const attr = !!o.attr;
  m.onBeforeCompile = s => {
    s.uniforms.uSky = m.userData.sky;
    s.uniforms.uSun = m.userData.sun;
    s.uniforms.uBake = shared.uBake;
    s.uniforms.uSunCol = shared.uSunCol;
    s.vertexShader = (attr ? 'attribute float aSky;\nattribute float aSun;\n' : '') + 'varying float vSky;\nvarying float vSun;\n' +
      s.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\n${attr ? 'vSky = aSky; vSun = aSun;' : 'vSky = 1.0; vSun = 0.0;'}`);
    s.fragmentShader = 'uniform float uSky;\nuniform float uSun;\nuniform float uBake;\nuniform vec3 uSunCol;\nvarying float vSky;\nvarying float vSun;\n' +
      s.fragmentShader.replace('#include <aomap_fragment>', `#include <aomap_fragment>
      {
        float sky = vSky * uSky;
        reflectedLight.indirectDiffuse *= mix(1.0, sky, uBake);
        reflectedLight.indirectSpecular *= mix(1.0, min(1.0, sky * 1.4), uBake);
        reflectedLight.indirectDiffuse += uBake * BRDF_Lambert(diffuseColor.rgb) * uSunCol * (vSun + uSun);
      }`);
  };
  m.customProgramCacheKey = () => `clay-${attr ? 'a' : 'u'}`;
  return m;
}

export const glassMat = () => new THREE.MeshPhysicalMaterial({
  color: TONES.glass, roughness: 0.05, transmission: 0, transparent: true, opacity: 0.35,
  clippingPlanes: [shared.clip], depthWrite: false, side: THREE.DoubleSide,
});

export const ledMat = () => new THREE.MeshBasicMaterial({color: TONES.led, clippingPlanes: [shared.clip]});
