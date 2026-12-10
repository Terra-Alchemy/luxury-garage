import {useEffect, useRef, useState} from 'react';
import {AframeViewer, WALK_FOV, type Mode, type Snapshot} from './viewer.ts';
import Garage from './Garage.tsx';
import {FLY_SPEED} from './walk.ts';
import Minimap, {MapPanel} from './Minimap.tsx';
import type {Layout} from '../layout.ts';

const FT = 0.3048;
const MAX_CUT = 32;
const CUTS: [string, number][] = [['Plan', 5], ['Loft', 12], ['Off', MAX_CUT]];
const ftIn = (m: number) => { const i = Math.round(m / 0.0254); return `${Math.floor(i / 12)}'-${i % 12}"`; };
// The Blender cameras worth a button, in the order of a walk through the building.
const TOUR = ['gable 3-4', 'gable elevation', 'long side', 'doors', 'lounge', 'lounge interior', 'glass run', 'linear planter', 'coffee table',
  'chair 3/4', 'library', 'kitchen', 'bays interior', 'lift', 'work zone', 'storage wall', 'olive', 'skylight roof', 'door ram'];
const label = (n: string) => n.charAt(0).toUpperCase() + n.slice(1);
// The cars, the patio's FJ40 and the laptop are downloaded models (CC BY 4.0), repainted in Blender: credited as their licence asks.
const CREDITS: [string, string, string][] = [
  ['Porsche 911 GT3 (992)', 'sohyalebret', 'https://sketchfab.com/3d-models/porsche-911-gt3-2022-39df8be273464c6980171f5758bfde97'],
  ['Porsche 911 Reimagined by Singer', 'weecheehong', 'https://sketchfab.com/3d-models/porsche-911-singer-30a53572d4384db88831b5198fe470d1'],
  ['Porsche 911 Turbo (930, 1975)', 'lionsharp', 'https://sketchfab.com/3d-models/free-1975-porsche-911-930-turbo-8568d9d14a994b9cae59499f0dbed21e'],
  ['Porsche 911 (classic)', 'PapaX007', 'https://sketchfab.com/3d-models/porsche-911-5eb2c59dd6f24b56af57d3e9fc29bf14'],
  ['Porsche 911 (1964)', 'tonielpro520', 'https://sketchfab.com/3d-models/1964-porsche-911-ab60b9e064e645ab96aeabe7772e4d49'],
  ['Toyota Land Cruiser FJ40 (1976)', 'tonielpro520', 'https://sketchfab.com/3d-models/1976-toyota-land-cruiser-fj40-a4e58b09ce48444ca6164834c310880d'],
  ['MacBook Pro 14" (2021)', 'akshatmittal', 'https://sketchfab.com/3d-models/2021-macbook-pro-14-m1-pro-m1-max-f6b0b940fb6a4286b18a674ef32af2d3'],
];

export type FoldMode = 'full' | 'split';
// Walk and fly on a touch screen: buttons that hold down the keys a keyboard would.
const PAD: [string, string, string, string][] = [
  ['KeyW', 'fwd', 'Forward', 'M8 3v10M4 7l4-4 4 4'], ['KeyA', 'left', 'Step left', 'M3 8h10M7 4 3 8l4 4'],
  ['KeyS', 'back', 'Back', 'M8 13V3M4 9l4 4 4-4'], ['KeyD', 'right', 'Step right', 'M13 8H3M9 4l4 4-4 4'],
];
const RISE: [string, string, string, string][] = [['KeyE', 'rise', 'Up', 'M3 3h10M8 13V6M5 9l3-3 3 3'], ['KeyQ', 'sink', 'Down', 'M3 13h10M8 3v7M5 7l3 3 3-3']];
const icon = (d: string) => <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>;

type Props = {layout: Layout; max: boolean; onMax: (on: boolean) => void; split: boolean; foldMode: FoldMode; onFoldMode: (m: FoldMode) => void};

// The 3D view and its controls: a views menu at the bottom left (the cameras from the Blender
// study, with the model credits), and navigation, level cut and display settings centred below.
// In a view narrower than 900 px or lower than 500 px (a phone, either way up, or a foldable's
// screen) they gather into one dock along the bottom, in one row or two, with finger-sized buttons,
// and the menus open above it. On a foldable's inside screen held upright the plan can take the lower half (split).
export default function ModelView({layout, max, onMax, split, foldMode, onFoldMode}: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({w: 0, h: 0});
  const [mapOn, setMapOn] = useState(true);
  const [held, setHeld] = useState('');
  const eng = useRef<AframeViewer | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [cut, setCut] = useState(MAX_CUT);
  const [ev, setEv] = useState(0);
  const [refl, setRefl] = useState(1);
  const [flySpeed, setFlySpeed] = useState(FLY_SPEED);
  const [walkFov, setWalkFov] = useState(WALK_FOV);
  const [settings, setSettings] = useState(false);
  const [cars, setCars] = useState(false);
  const [full, setFull] = useState(false);
  const [current, setCurrent] = useState('Overview');
  const [menu, setMenu] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const e = new AframeViewer(hostRef.current!, setSnap);
    eng.current = e;
    if (import.meta.env.DEV) (window as unknown as {viewer: AframeViewer}).viewer = e;
    return () => { e.dispose(); eng.current = null; };
  }, []);
  useEffect(() => { eng.current?.setCut(cut >= MAX_CUT ? null : cut * FT); }, [cut]);
  useEffect(() => { eng.current?.setExposure(ev); }, [ev]);
  useEffect(() => { eng.current?.setReflections(refl); }, [refl]);
  useEffect(() => { eng.current?.setFlySpeed(flySpeed); }, [flySpeed]);
  useEffect(() => { eng.current?.setWalkFov(walkFov); }, [walkFov]);
  useEffect(() => {
    const onFull = () => setFull(document.fullscreenElement === rootRef.current);
    document.addEventListener('fullscreenchange', onFull);
    return () => document.removeEventListener('fullscreenchange', onFull);
  }, []);
  // The views menu closes on a click outside it or on Esc.
  useEffect(() => {
    if (!menu) return;
    const onDown = (e: PointerEvent) => { if (!menuRef.current?.contains(e.target as Node)) setMenu(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenu(false); };
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('pointerdown', onDown); document.removeEventListener('keydown', onKey); };
  }, [menu]);
  // The size of the view itself (less than the page in the split layout), for the dock.
  useEffect(() => {
    const el = viewRef.current!;
    const ro = new ResizeObserver(() => setBox(b => (b.w === el.clientWidth && b.h === el.clientHeight ? b : {w: el.clientWidth, h: el.clientHeight})));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  // A browser with the Fullscreen API takes the view to full screen; iPhone Safari has none for a
  // page, and on a foldable the page's own full view is the one that follows the tilt: there the
  // button gives the model the whole page instead, the site header stepping aside.
  const nativeFull = document.fullscreenEnabled && layout.device !== 'fold';
  const toggleFull = () => {
    if (!nativeFull) { onMax(!max); return; }
    if (document.fullscreenElement) void document.exitFullscreen(); else void rootRef.current?.requestFullscreen().catch(() => {});
  };
  const fullOn = nativeFull ? full : max;
  const compact = box.w > 0 && (box.w < 900 || box.h < 500);
  // one row needs about 820 px; under that, or with the view upright, the dock takes two
  const narrow = compact && (box.w < 820 || box.h > box.w);
  // the foldable upright has the layout switch in place of the plan's: there the corner plan always shows
  const foldUp = layout.device === 'fold' && layout.portrait;
  const mapW = compact && (box.w < 720 || box.h < 560) ? 160 : 260;
  const press = (code: string, down: boolean) => { eng.current?.press(code, down); setHeld(h => (down ? h + code : h.replaceAll(code, ''))); };
  const padBtn = ([code, cls, name, d]: [string, string, string, string]) => <button key={code} type="button" className={`${cls}${held.includes(code) ? ' held' : ''}`} aria-label={name}
    onPointerDown={e => { press(code, true); try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* not a live pointer */ } }}
    onPointerUp={() => press(code, false)} onPointerCancel={() => press(code, false)} onLostPointerCapture={() => press(code, false)}
    onContextMenu={e => e.preventDefault()}>{icon(d)}</button>;

  const mode = snap?.mode ?? 'orbit';
  useEffect(() => setHeld(''), [mode]);
  const view = (name: string) => {
    if (name === 'Plan' && cut >= MAX_CUT) setCut(5);
    else if (name !== 'Plan' && cut < MAX_CUT) setCut(MAX_CUT);
    setCurrent(name);
    setMenu(false);
    eng.current?.view(name);
  };
  const keys = mode === 'walk'
    ? ['W A S D walk', 'Shift run', 'F fly', 'Drag to look', 'Esc exit']
    : ['W A S D fly', 'E / Q up and down', 'Shift fast', 'F walk', 'Drag to look', 'Esc exit'];
  const cams = snap?.cameras ?? [];
  const tour = TOUR.map(n => cams.find(c => c.name === n)).filter(c => !!c);
  const rest = cams.filter(c => !TOUR.includes(c.name));
  const order = ['Overview', 'Plan', ...tour.map(c => c.name), ...rest.map(c => c.name)];
  const step = (d: number) => { const i = order.indexOf(current); view(order[(i + d + order.length) % order.length]); };
  const item = (n: string) => <button key={n} type="button" role="menuitemradio" aria-checked={current === n} className={current === n ? 'on' : ''} onClick={() => view(n)}>{label(n)}</button>;

  const cls = ['md', compact && 'compact', narrow && 'narrow', layout.touch && 'touch'].filter(Boolean).join(' ');
  const touchPad = layout.touch && mode !== 'orbit' && snap?.ready;

  return <div className={split ? 'md-wrap split' : 'md-wrap'} ref={rootRef}>
  <div className={cls} ref={viewRef} style={{'--mdh': `${box.h}px`} as React.CSSProperties}>
    <div className="md-canvas" ref={hostRef} />
    {mode !== 'orbit' && !layout.touch && <div className="md-keys">{keys.map(k => <span key={k}>{k}</span>)}</div>}
    {touchPad && <div className="md-pad" role="group" aria-label={mode === 'walk' ? 'Walk' : 'Fly'}>
      {PAD.map(padBtn)}
      {mode === 'fly' && RISE.map(padBtn)}
    </div>}

    {snap && !snap.ready && <div className="md-bake" role="status">
      {snap.error
        ? <span>Could not load the model: {snap.error}</span>
        : <><span>Loading the model</span><i><b style={{width: `${Math.round(snap.loaded * 100)}%`}} /></i><em>{Math.round(snap.loaded * 100)}%</em></>}
    </div>}

    {snap?.plan && !split && box.w > 0 && <Minimap viewer={eng.current} plan={snap.plan} width={mapW} hidden={!(mapOn || foldUp) || (current === 'Plan' && mode === 'orbit')} />}

    <div className="md-dock">
    <div className="md-views" ref={menuRef} role="group" aria-label="Views">
      <button type="button" className="md-step" aria-label="Previous view" title="Previous view" onClick={() => step(-1)}>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M7.5 2.5 4 6l3.5 3.5" /></svg>
      </button>
      <button type="button" className={menu ? 'md-views-btn on' : 'md-views-btn'} aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu(o => !o)} title="Choose a view">
        <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"><path d="M1.5 5.5h2.2l1.3-2h6l1.3 2h2.2v8h-13z" /><circle cx="8" cy="9.2" r="2.4" /></svg>
        <span>{label(current)}</span>
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M2 6.5 5 3.5l3 3" /></svg>
      </button>
      <button type="button" className="md-step" aria-label="Next view" title="Next view" onClick={() => step(1)}>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M4.5 2.5 8 6 4.5 9.5" /></svg>
      </button>
      {menu && <div className="md-menu" role="menu" aria-label="Views">
        <div className="md-menu-list">
          <div className="md-menu-group">{['Overview', 'Plan'].map(item)}</div>
          <span className="md-menu-label">Walk-through</span>
          <div className="md-menu-group">{tour.map(c => item(c.name))}</div>
          {rest.length > 0 && <>
            <span className="md-menu-label">More</span>
            <div className="md-menu-group">{rest.map(c => item(c.name))}</div>
          </>}
        </div>
        <details className="md-menu-credits">
          <summary>Credits</summary>
          <ul>
            {CREDITS.map(([car, by, url]) => <li key={url}>{car}: model by <a href={url} target="_blank" rel="noreferrer">{by}</a>, CC BY 4.0, repainted</li>)}
            <li>Plants from Quixel Megascans.</li>
          </ul>
        </details>
      </div>}
    </div>
    <div className="md-bar" role="toolbar" aria-label="3D view controls">
      <div className="md-seg" role="group" aria-label="Navigation">
        {(['orbit', 'walk', 'fly'] as Mode[]).map(m => <button key={m} type="button" disabled={!snap?.ready} className={mode === m ? 'on' : ''} aria-pressed={mode === m} onClick={() => eng.current?.setMode(m)}>{{orbit: 'Orbit', walk: 'Walk', fly: 'Fly'}[m]}</button>)}
      </div>
      <div className="md-cut" role="group" aria-label="Level cut">
        <span>Cut <b>{cut >= MAX_CUT ? 'Off' : ftIn(cut * FT)}</b></span>
        <input type="range" min={1} max={MAX_CUT} step={0.5} value={cut} disabled={mode === 'walk'} onChange={e => setCut(Number(e.target.value))} aria-label="Level cut height" />
        <div className="md-seg">
          {CUTS.map(([name, h]) => <button key={name} type="button" disabled={mode === 'walk'} className={cut === h ? 'on' : ''} onClick={() => setCut(h)}>{name}</button>)}
        </div>
      </div>
      <div className="md-more">
        {foldUp
          ? <div className="md-seg md-layout" role="group" aria-label="Layout">
            <button type="button" className={foldMode === 'full' ? 'on' : ''} aria-pressed={foldMode === 'full'} aria-label="Model only" title="Model only" onClick={() => onFoldMode('full')}>
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"><rect x="2.5" y="1.5" width="11" height="13" rx="1.5" /></svg>
            </button>
            <button type="button" className={foldMode === 'split' ? 'on' : ''} aria-pressed={foldMode === 'split'} aria-label="Model above, plan below" title="Model above, plan below" onClick={() => onFoldMode('split')}>
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"><rect x="2.5" y="1.5" width="11" height="13" rx="1.5" /><path d="M2.5 9h11" /><path d="M5 11.5h2.5" strokeLinecap="round" /></svg>
            </button>
          </div>
          : compact && snap?.plan && <button type="button" className={mapOn ? 'on' : ''} aria-pressed={mapOn} aria-label={mapOn ? 'Hide the plan' : 'Show the plan'} title={mapOn ? 'Hide the plan' : 'Show the plan'} onClick={() => setMapOn(o => !o)}>
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"><path d="M1.5 3.5 5.5 2l5 1.5 4-1.5v10.5l-4 1.5-5-1.5-4 1.5z" /><path d="M5.5 2v10.5M10.5 3.5V14" /></svg>
          </button>}
        <button type="button" className={fullOn ? 'on' : ''} aria-pressed={fullOn} aria-label={fullOn ? 'Exit full screen' : 'Full screen'} title={fullOn ? (nativeFull ? 'Exit full screen (Esc)' : 'Exit full screen') : 'Full screen'} onClick={toggleFull}>
          {fullOn
            ? <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><path d="M6 2v4H2M10 2v4h4M6 14v-4H2M10 14v-4h4" /></svg>
            : <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><path d="M2 6V2h4M14 6V2h-4M2 10v4h4M14 10v4h-4" /></svg>}
        </button>
        {snap?.garage && <button type="button" className={cars ? 'on' : ''} aria-expanded={cars} aria-label="Cars and doors" title="Cars and doors" onClick={() => { setCars(o => !o); setSettings(false); }}>
          <svg width="18" height="16" viewBox="0 0 18 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><path d="M2 11V8.5l1.6-3.6A1.5 1.5 0 0 1 5 4h8a1.5 1.5 0 0 1 1.4.9L16 8.5V11H2ZM2 8.5h14" /><circle cx="5" cy="11.5" r="1.5" /><circle cx="13" cy="11.5" r="1.5" /></svg>
        </button>}
        {cars && snap?.garage && <Garage rig={eng.current?.garage ?? null} state={snap.garage} />}
        <button type="button" className={settings ? 'on' : ''} aria-expanded={settings} aria-label="Display settings" onClick={() => { setSettings(o => !o); setCars(false); }}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"><path d="M2 4.5h7M12 4.5h2M2 11.5h2M7 11.5h7" /><circle cx="10.5" cy="4.5" r="1.5" /><circle cx="5.5" cy="11.5" r="1.5" /></svg>
        </button>
        {settings && <div className="md-pop">
          <label className="md-field">
            <span>Exposure <b>{ev > 0 ? '+' : ''}{ev.toFixed(1)} EV</b></span>
            <input type="range" min={-2} max={3} step={0.1} value={ev} onChange={e => setEv(Number(e.target.value))} aria-label="Exposure" />
          </label>
          <label className="md-field">
            <span>Reflections <b>{Math.round(refl * 100)}%</b></span>
            <input type="range" min={0} max={2} step={0.05} value={refl} onChange={e => setRefl(Number(e.target.value))} aria-label="Reflections" />
          </label>
          <label className="md-field">
            <span>Fly speed <b>{flySpeed.toFixed(2).replace(/0$/, '')} m/s</b></span>
            <input type="range" min={0.25} max={6} step={0.25} value={flySpeed} onChange={e => setFlySpeed(Number(e.target.value))} aria-label="Fly speed" />
          </label>
          <label className="md-field">
            <span>Walk view <b>{walkFov}°</b></span>
            <input type="range" min={60} max={120} step={5} value={walkFov} onChange={e => setWalkFov(Number(e.target.value))} aria-label="Walk and fly field of view" />
          </label>
        </div>}
      </div>
    </div>
    </div>
  </div>
  {split && snap?.plan && <MapPanel viewer={eng.current} plan={snap.plan} />}
  </div>;
}
