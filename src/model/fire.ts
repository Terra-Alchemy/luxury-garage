import * as THREE from 'three';

// The patio's linear gas fire, alive. The model's flames are a row of thin cones standing in the burner trough
// (blender/aframe_patio.py, node extras flame: 1 for the outer tongues, 2 for their cores). Here they get an
// additive material whose shader stretches and sways each cone's tip on its own noise and shades it from a
// white-yellow root to an orange tip that fades out; a soft glow over the trough flickers with them. The rest of
// the light is baked, so nothing else moves. It only draws while the fire is on screen and near, and holds still
// for visitors who ask for reduced motion.
//
// The animation is off for now (ANIMATE): while it runs the viewer redraws the whole model every frame, which
// an integrated GPU manages at about 10 fps (the viewer otherwise draws only when the view changes). The flames
// stand still, shaped as at time 0.
const ANIMATE = false;

const NOISE = /* glsl */ `
float flameN(float s, float t) {
  return 0.5 + 0.25 * sin(t * 6.1 + s * 3.7) + 0.15 * sin(t * 11.3 + s * 7.1) + 0.1 * sin(t * 17.9 + s * 1.3);
}`;

export class Fire {
  private time = {value: 0};
  private box = new THREE.Box3();
  private frustum = new THREE.Frustum();
  private pv = new THREE.Matrix4();
  private mid = new THREE.Vector3();
  private still = window.matchMedia('(prefers-reduced-motion: reduce)');
  private meshes: THREE.Mesh[] = [];

  constructor(private clip: THREE.Plane) {}

  /** Take over one of the flame meshes. */
  adopt(mesh: THREE.Mesh, core: boolean) {
    const g = mesh.geometry;
    g.computeBoundingBox();
    const base = g.boundingBox!.min.y;
    // front faces only (the cones are closed); out of the tone mapping, which whitens anything bright at the scene's exposure
    const m = new THREE.MeshBasicMaterial({transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false});
    m.clippingPlanes = [this.clip];
    m.onBeforeCompile = sh => {
      sh.uniforms.uTime = this.time;
      sh.uniforms.uBase = {value: base};
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', `#include <common>\nuniform float uTime; uniform float uBase; varying float vK;${NOISE}`)
        .replace('#include <begin_vertex>', `#include <begin_vertex>
          float h = max(transformed.y - uBase, 0.0);
          float k = clamp(h / ${core ? '0.13' : '0.23'}, 0.0, 1.0);
          float s = transformed.x * 9.0;               // the tongues stand about 7 cm apart: each its own phase
          transformed.y = uBase + h * (0.5 + flameN(s, uTime));
          transformed.x += k * k * 0.035 * sin(uTime * 4.3 + s * 2.1);
          transformed.z += k * k * 0.02 * sin(uTime * 5.7 + s * 1.7);
          vK = k;`);
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nvarying float vK;')
        .replace('#include <color_fragment>', `#include <color_fragment>
          vec3 hot = ${core ? 'vec3(1.0, 0.62, 0.2)' : 'vec3(1.0, 0.34, 0.04)'};
          diffuseColor.rgb = mix(hot, vec3(0.55, 0.07, 0.005), smoothstep(0.1, 0.9, vK));
          diffuseColor.a = (1.0 - smoothstep(0.3, 1.0, vK)) * ${core ? '0.6' : '0.75'};`);
    };
    m.customProgramCacheKey = () => (core ? 'flame-core' : 'flame');
    mesh.material = m;
    mesh.frustumCulled = false;                       // the tips reach past the cones' own bounds
    mesh.renderOrder = core ? 3 : 2;
    mesh.userData.noCollide = 1;
    this.meshes.push(mesh);
  }

  /** Once the model is in place: the glow over the trough, flickering with the flames. */
  finish(scene: THREE.Scene) {
    if (!this.meshes.length) return;
    this.box.makeEmpty();
    for (const m of this.meshes) this.box.expandByObject(m);
    const size = this.box.getSize(new THREE.Vector3()), c = this.box.getCenter(new THREE.Vector3());
    const hw = size.x / 2 + 0.25, hd = size.z / 2 + 0.3;
    const m = new THREE.MeshBasicMaterial({transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false});
    m.clippingPlanes = [this.clip];
    m.onBeforeCompile = sh => {
      sh.uniforms.uTime = this.time;
      sh.uniforms.uHalf = {value: new THREE.Vector2(hw, hd)};
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\nuniform vec2 uHalf; varying vec2 vQ;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvQ = position.xy / uHalf;');
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', `#include <common>\nuniform float uTime; varying vec2 vQ;${NOISE}`)
        .replace('#include <color_fragment>', `#include <color_fragment>
          vec2 q = vQ * vec2(1.0, 1.6);
          float e = 1.0 - smoothstep(0.15, 1.0, length(vec2(max(abs(q.x) - 0.75, 0.0) * 4.0, q.y)));
          float f = 0.75 + 0.5 * (flameN(vQ.x * 6.0, uTime) - 0.5);
          diffuseColor.rgb = vec3(0.8, 0.26, 0.04);
          diffuseColor.a = e * f * 0.25;`);
    };
    m.customProgramCacheKey = () => 'flame-glow';
    const glow = new THREE.Mesh(new THREE.PlaneGeometry(hw * 2, hd * 2), m);
    glow.rotation.x = -Math.PI / 2;
    glow.position.set(c.x, this.box.min.y + 0.014, c.z);   // just over the concrete top, which stands 12 mm over the beads
    glow.renderOrder = 1;
    glow.userData.noCollide = 1;
    scene.add(glow);
  }

  /** Advance the flames: true while they are worth drawing every frame. */
  update(dt: number, cam: THREE.Camera): boolean {
    // in development, window.__fireMotion = true shows it moving under reduced motion too
    const force = import.meta.env.DEV && (window as unknown as {__fireMotion?: boolean}).__fireMotion;
    if (!this.meshes.length || ((!ANIMATE || this.still.matches) && !force)) return false;
    this.frustum.setFromProjectionMatrix(this.pv.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse));
    if (!this.frustum.intersectsBox(this.box) || cam.position.distanceTo(this.box.getCenter(this.mid)) > 60) return false;
    this.time.value += dt;
    return true;
  }
}
