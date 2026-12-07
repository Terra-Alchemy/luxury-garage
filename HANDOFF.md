# Collector's Garage: where the work stands (2026-12-07)

The site shows the A-frame garage study from Blender, with its light baked in Cycles. It replaces the
earlier procedural white-clay garage (engine, lifts, in-browser daylight bake), which is gone from `src/`.

## Pipeline
1. `blender/aframe_study.py` builds the model (Blender 5.3) and saves `exports/aframe/aframe-study.blend`
   (`--ceiling slats --views final --save`). It imports `public/cars/*.glb` and `public/furniture/wells-lounge.glb`,
   so those stay in the repo even though the page no longer loads them directly.
   - Floor: polished terrazzo, a seamless 1.6 m tile drawn with numpy into `exports/aframe/models/terrazzo-floor-2048-r<n>.png`
     (bump `TZ_REV` to redraw it).
   - Paving: clay brick pavers (2-1/4" x 8") in a 45 deg herringbone with a soldier-course edge, on the driveway apron
     (`APRON`) and the patio (`PATIO_R`: the covered porch plus `PATIO` = 14'-0" past the gable frame, the building's
     width). Two seamless tiles drawn with numpy into `exports/aframe/models/paver-{herringbone,soldier}-2048-r<n>.png`
     with a `-height` map for bump (bump `HB_REV` to redraw). `paved()` lays a field and its borders; the west garden
     drifts start past the patio and `_clear()` keeps plants off the paving.
   - Cars: painted per car in `PAINT` (Guards red GT3, oak green Singer, black 930, slate classic, Bahama yellow 1964).
   - Landscape: Quixel Megascans desert plants from Fab (yucca, column and barrel cactus, aloe, red fountain grass,
     rhazya, rosemary, kangaroo paw), placed in drifts by `drift()`, plus seven olive trees; the scans live in
     `exports/aframe/models/megascans/<plant>/` (not in git: download the Mid-quality zips from Fab again if missing).
   - Moving parts are tagged `move` (door leaves, lift carriages, ramps, cables) and the rig is stored on the scene
     as `web_rig` for the export. For the web bake build it with every door closed:
     `blender -b --python blender/aframe_study.py -- --open "" --save --out <folder>` and bake that blend.
2. `blender/export_web.py` bakes and exports the web model into `public/aframe/`:
   ```
   blender -b exports/aframe/aframe-study.blend --python blender/export_web.py -- --samples 4096 --atlas 4096
   ```
   - Procedural colours are baked to textures (UV 0) or per vertex (`_alb`); Megascans scans get their colour lift
     in the pixels and opacity in alpha.
   - Lighting (Cycles diffuse, direct + indirect, no colour): lightmap atlases on UV 1 for ordinary meshes
     (`aframe-lm-<n>.webp`, sRGB of light / scale), per vertex (`_irr`) for dense meshes (plants, cacti, cars).
   - `aframe-<part>.glb` (building, interior, landscape, cars; Draco, WebP textures) and `aframe.json` (lightmap files
     and scales, the Blender cameras, sun, and the rig: door hinges and rams, lift travel, car positions and wheel hubs).
   - Moving parts share one atlas (`m`) baked in their closed / raised pose; the cars are hidden while the atlases
     bake (no car shadows left on the floor) and lit per vertex, body and each wheel apart.
   - A quick test: `-- --samples 16 --atlas 1024 --alb 60 --albmax 512 --out <somewhere>`.
3. `src/model/viewer.ts` loads them: no lights; each material gets its lightmap or per-vertex light through a shader
   patch, and reflections come from a cube map of the baked model (specular only). Orbit, the Blender cameras as views,
   walk and fly (`walk.ts`, capsule against a BVH of the model), level cut, exposure, reflections, full screen.
4. `src/model/rig.ts` runs the moving parts: each is hung on a pivot at its hinge; the door rams are drawn live;
   the cars drive out onto the apron and back (`Garage.tsx`, the car button in the toolbar) in stacker order, with
   a light gain as they come into the sun and a soft shadow under them. Moving parts collide with the walker
   in their own frames.

## Deploy
Cloudflare Pages from GitHub Actions (`.github/workflows/deploy.yml`): a PR deploys a preview at
`<branch>.luxury-garage.pages.dev`; merging to `main` deploys the live site (garage.alchemyllc.us).
Pages takes files up to 25 MiB each.
