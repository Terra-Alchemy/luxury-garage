# Collector's Garage: where the work stands (2026-12-07)

The site shows the A-frame garage study from Blender, with its light baked in Cycles. It replaces the
earlier procedural white-clay garage (engine, lifts, in-browser daylight bake), which is gone from `src/`.

## Pipeline
1. `blender/aframe_study.py` builds the model (Blender 5.3) and saves `exports/aframe/aframe-study.blend`
   (`--ceiling slats --views final --save`). It imports `public/cars/*.glb` and `public/furniture/wells-lounge.glb`,
   so those stay in the repo even though the page no longer loads them directly.
2. `blender/export_web.py` bakes and exports the web model into `public/aframe/`:
   ```
   blender -b exports/aframe/aframe-study.blend --python blender/export_web.py -- --samples 4096 --atlas 4096
   ```
   - Procedural colours are baked to textures (UV 0) or per vertex (`_alb`); Megascans scans get their colour lift
     in the pixels and opacity in alpha.
   - Lighting (Cycles diffuse, direct + indirect, no colour): lightmap atlases on UV 1 for ordinary meshes
     (`aframe-lm-<n>.webp`, sRGB of light / scale), per vertex (`_irr`) for dense meshes (plants, cacti, cars).
   - `aframe.glb` (Draco, WebP textures) and `aframe.json` (lightmap files and scales, the Blender cameras, sun).
   - A quick test: `-- --samples 16 --atlas 1024 --alb 60 --albmax 512 --out <somewhere>`.
3. `src/model/viewer.ts` loads them: no lights; each material gets its lightmap or per-vertex light through a shader
   patch, and reflections come from a cube map of the baked model (specular only). Orbit, the Blender cameras as views,
   walk and fly (`walk.ts`, capsule against a BVH of the model), level cut, exposure, reflections, full screen.

## Deploy
Cloudflare Pages from GitHub Actions (`.github/workflows/deploy.yml`): a PR deploys a preview at
`<branch>.luxury-garage.pages.dev`; merging to `main` deploys the live site (garage.alchemyllc.us).
Pages takes files up to 25 MiB each.
