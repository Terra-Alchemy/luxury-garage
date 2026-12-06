# Collector's Garage: where the work stands (2026-12-05)

White-clay 4-car garage viewer, built in the style of the live Mesa Townhomes site
(`arch-3d-viewer` repo, **origin/main** `viewer/`, deployed at mesa-townhomes.alchemy-web.workers.dev;
local `main` there is stale, so use `origin/main`). Nothing is committed yet. Git is on branch `main`.

## Done (src/model)
- `layout.ts`: dimensions. 56'×34', 15' ceiling, 4 bays of 12'-6", 10'×9' glass doors, lift spec.
- `geo.ts`, `materials.ts`: watertight geometry helpers; clay shader with baked `aSky`/`aSun`.
- `garage.ts`: shell, skylights, clerestories, site, door tracks, EV chargers, storage walls
  (back cabinetry, detailing counter, TV, tool chest; east wheel rack; west entry, drop zone, sport storage).
- `wheel.ts`, `cars.ts`: 8 lofted cars. Cullinan/SF90 in bay 1, G63/Revuelto in bay 2, DB12/GT3 RS in bay 3,
  750S/Chiron in bay 4. Upper car on the lift, lower car under it.
- `lifts.ts`: four-post lift. Static posts, anchors and power unit; moving carriage, ramps and cables.
- `bake.ts`, `bake.worker.ts`: in-browser daylight bake (worker pool, BVH, 3 bounces, sun bounce,
  probes, daylight factor).
- `walk.ts`: walk and fly, with box colliders. `sun.ts`: sun position.
- `engine.ts`: GarageEngine. Scene, poche and cut, linework, bake and probes, sun, DF overlay,
  car/lift/door sequences, clearance dimensions, name tags, views, walk/fly.
- `ModelView.tsx` (toolbar plus Cars/Lifts/Daylight panel) and `Minimap.tsx`. Written; not yet compiled.

## Status (later the same day)
- App.tsx, styles.css and index.html are written; tsc is clean and the build works.
- Published as an artifact: https://claude.ai/artifact/7QLgr8SEUMUtmL7U23WHu6 (owner-only).
- Bake: 85k points in about 2.5 s. Reflectance is 0.7 for clay, 0.4 for the slab, 0.3 for the apron, 0.2 for the ground.
  Empty-floor daylight factor: 13% average, 2.4% lowest. Glazing is 57% of the floor area.
- Blender: in dev, `window.garage.exportGLB()` posts to `/__export`, which writes `exports/garage.glb` and `exports/sun.json`.
  `python blender/bridge.py code blender/load_garage.py` loads them into a running Blender through the MCP add-on's
  socket (port 9876). `exports/garage.blend` is saved.
- Blender MCP: the pinned package `mcp-for-blender@2.4.1` is correct (ahujasid; 2.5.0 is the latest). The add-on is
  installed in Blender 5.3. Its tools load only in a session started in this folder, after the user approves the
  project's `.mcp.json`.

## Possible next steps
- An optional cut box for Blender, and a Cycles render of the interior to match the bake.

## Lifts: Rotary Direct Lift Pro Park 9 Plus (later the same day)
- `layout.ts` LIFT now follows the PP9P cut sheet (Direct.PP9PLUS.Cutsheet.04.01.2025):
  - 109 1/2" clear between 6" columns, columns 8'-1" tall, 16'-1 1/8" long without ramps.
  - 20" runways 39" apart, 4 3/4" runway height, 84" maximum rise, 79 1/4" clear under the runways.
  - 37" ramps. The lift is centred on CAR_Z.
- `lifts.ts`:
  - The cross-beams sit flush with the runways and have slider housings round the columns.
  - Four drip trays, a bottle-jack tray, and a cylinder by the driver-side runway.
  - Power unit on a 90-degree bracket on the front-left column, with the single-point lock release.
- The car notes in `cars.ts` now compute their clearances from the lift spec.

## Detailed cars (five Porsches converted)
- `assets/cars.json` lists each car: source folder, output GLB, real length, yaw, triangle budget and credit.
- Downloads go in `assets/cars-src/<id>/` (gitignored). The five Sketchfab zips are there; Sketchfab needs a login, which only works through Epic, and Epic's bot check fails in the app's built-in browser, so download in real Chrome.
- `python blender/bridge.py code blender/prep_car.py` runs every job that has a download into `public/cars/<id>.glb` plus a `.json` report. Prepend `ONLY='<id>'` and/or `FORCE=True` to the script to run one car or redo it. It:
  - Imports the download into a scene of its own ("Car <id>").
  - Turns it long in Y, applies `yaw` (Sketchfab glTFs face Blender -Y, so all five use 180), and scales it to its real length.
  - Sorts the materials into clay classes; cuts clear-coat shells and shadow cards (material names), and drops a flat ground plane as wide as the model.
  - Welds the seam-split triangles back into solid parts.
  - Finds each corner's tyre (round, on the ground, outboard) and keeps only the pieces inside its cylinder as Wheel_FL/FR/RL/RR, origin at the hub; centres the car on its wheel track.
  - Decimates to the triangle budget and writes a Draco GLB.
- Check each car with a side render: nose toward the back wall (-Z in three), wheels on the floor, report size close to the real car.
- `src/model/detailed.ts` loads the GLBs (Draco decoder in `public/draco`).
- The procedural massing cars are gone: `cars.ts` lists only the five Porsches, each with its GLB, size and credit. The engine puts an invisible box the car's size in its place, then swaps in the model when it loads (`loadCar`). The Cars panel credits each one.
- Layout: bay 1 992 GT3 (sohyalebret), bay 2 Singer 911 (weecheehong), bay 3 930 Turbo (lionsharp), each parked under its lift; bay 4 has the 1964 911 (tonielpro520) on the lift and the classic 911 (PapaX007) under it. The lifts in bays 1-3 stay up, empty.
- Detailed meshes get no poche or edge lines because they are not closed solids.

## Lounge (fifth bay)
- `layout.ts`: the building is 68'-6" wide, five 12'-6" bays. The four car bays keep their coordinates (`BAYS`, centred on x = 0); the fifth bay is at the west end (`LOUNGE_X`), beside the house entry, with no lift. `X_W` / `X_E` are the inside faces of the west and east walls, `DOORS` is every bay's door, and `X_MID` centres the views, the sun's shadow box and the daylight grid.
- `blender/prep_lounge.py` appends the Crate & Barrel Wells sectional (frame and simulated cushions), its rug and round coffee table from `../arch-3d-viewer/model/source/townhome_1unit.blend` (living room L1; that file is only read). It turns the set to face east, sorts it into clay classes (Leather, Legs, Rug, Table), halves the cushion mesh and writes `public/furniture/wells-lounge.glb` (about 100 KB) and a `.json` report. Run it headless: `blender -b --factory-startup --python blender/prep_lounge.py`.
- `engine.ts` `loadLounge()` places it at `LOUNGE` (sectional back on the west wall, chaise toward the doors), with a satin clay for the leather and a daylight probe like the cars. `garage.ts` adds its colliders and plan; the lounge door is a door rig that stays shut.
- The west wall's sport storage (bike, golf bags) made way for the sectional; the house entry stair and drop zone stay.

## Deploy
- GitHub: Terra-Alchemy/luxury-garage (public). Every change goes through a pull request.
- `.github/workflows/deploy.yml` builds with Vite and publishes `dist/` to the Cloudflare Pages project `luxury-garage`: a PR gets a preview at `<branch>.luxury-garage-14z.pages.dev` (linked in a PR comment); merging to `main` deploys https://luxury-garage-14z.pages.dev, also served at https://garage.alchemyllc.us (custom domain on the Pages project; its DNS is a CNAME `garage` -> `luxury-garage-14z.pages.dev` in the alchemyllc.us zone).
- Repo variable `CLOUDFLARE_ACCOUNT_ID` and secret `CLOUDFLARE_API_TOKEN` are set. Never deploy from this computer.
