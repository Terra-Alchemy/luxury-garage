# Collector's Garage

A 3D study of an A-frame collector's garage with stacked storage lifts (Rotary Direct Lift Pro Park 9 Plus), five detailed Porsches that drive in and out, a lounge bay with a Wells leather sectional, a desert garden, and a walkthrough, its light baked in Blender Cycles. Built with React, TypeScript, Vite and three.js.

```
npm install
npm run dev
```

Pull requests deploy a preview to Cloudflare Pages; merging to `main` deploys the live site. See `HANDOFF.md` for how the model, the bake and the moving parts work.

## Saved views

The views menu's saved views, and the built-in views deleted from it, are one shared list kept by a Pages Function (`functions/api/views.ts`) in Workers KV. The live site and the pull request previews each have their own namespace (`wrangler.toml`). Anyone can see the list. Saving and deleting take the edit passcode: the `EDIT_PASSCODE` secret on the Pages project (Settings, Variables and Secrets), set for Production and for Preview. A new passcode takes effect at the next deploy.

`npm run dev` has no server behind it, so the menu shows only the built-in views there. `npm run preview` builds the site and serves it with the function and a local copy of the store; put `EDIT_PASSCODE=<anything>` in `.dev.vars` (not in git) to try editing.

## Car models

The detailed Porsches are free models from Sketchfab under CC BY 4.0, prepared with `blender/prep_car.py` and painted in the Blender study. The site credits each one when it is shown:

- Porsche 911 GT3 (992) by sohyalebret
- Porsche 911 (classic) by PapaX007
- Porsche 911 (1964) by tonielpro520
- Porsche 911 Singer by weecheehong
- Porsche 911 Turbo (930, 1975) by lionsharp

The FJ40 on the patio's display plinth is *1976 Toyota Land Cruiser FJ40* by tonielpro520 on Sketchfab, CC BY 4.0, kept with the downloaded models in `exports/aframe/models/fj40/` (not in git) and refinished in the study (`blender/aframe_patio.py`). The patio's plants are from the Leaf library, thinned for the web by the same script.

The MacBook Pro 14" on the coffee table is *2021 Macbook Pro 14" (M1 Pro / M1 Max)* by akshatmittal on Sketchfab, CC BY 4.0, kept in `assets/models/` and recoloured in the study.

The plants are Quixel Megascans scans from Fab.
