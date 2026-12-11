import {useEffect, useRef, useState} from 'react';
import {AframeViewer, WALK_FOV, type Mode, type Snapshot} from './viewer.ts';
import Garage from './Garage.tsx';
import {FLY_SPEED} from './walk.ts';
import Minimap, {MapPanel} from './Minimap.tsx';
import type {Layout} from '../layout.ts';
import {EditError, editShared, fetchShared, loadPass, NAME_MAX, nextName, storePass, type Edit, type SavedView, type Shared} from './views.ts';

const FT = 0.3048;
const MAX_CUT = 32;
const CUTS: [string, number][] = [['Plan', 5], ['Loft', 12], ['Off', MAX_CUT]];
const ftIn = (m: number) => { const i = Math.round(m / 0.0254); return `${Math.floor(i / 12)}'-${i % 12}"`; };
// The Blender cameras worth a button, in the order of a walk through the building.
const TOUR = ['gable 3-4', 'gable elevation', 'long side', 'doors', 'lounge', 'lounge interior', 'glass run', 'linear planter', 'coffee table',
  'chair 3/4', 'library', 'kitchen', 'bays interior', 'lift', 'work zone', 'storage wall', 'olive', 'skylight roof', 'door ram'];
const label = (n: string) => n.charAt(0).toUpperCase() + n.slice(1);
// A saved view's place in the menu's order: its id, kept apart from the built-in views' names.
const savedKey = (v: SavedView) => `saved:${v.id}`;
const TRASH = <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2.5 4.5h11M6.5 4.5v-2h3v2M4 4.5l.6 8.6a1 1 0 0 0 1 .9h4.8a1 1 0 0 0 1-.9l.6-8.6M6.7 7.2v4M9.3 7.2v4" /></svg>;
const EYE = 'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8Z';
const LOCK = <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="7" width="10" height="7" rx="1.5" /><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" /></svg>;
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

type Props = {layout: Layout; max: boolean; onMax: (on: boolean) => void; split: boolean; foldMode: FoldMode; onFoldMode: (m: FoldMode) => void;
  bare: boolean; onBare: (on: boolean) => void};

// The 3D view and its controls: a views menu at the bottom left (the cameras from the Blender
// study, with the model credits), and navigation, level cut and display settings centred below.
// In a view narrower than 900 px or lower than 500 px (a phone, either way up, or a foldable's
// screen) they gather into one dock along the bottom, in one row or two, with finger-sized buttons,
// and the menus open above it. On a foldable's inside screen held upright the plan can take the lower half (split).
//
// The views menu has a shared list on the server (views.ts): "Save this view" keeps the camera on screen
// under a name, and each view but Overview has a bin, which asks before it deletes. Everyone sees the
// same list; saving and deleting appear once "Edit views" has been unlocked with the edit passcode.
// "bare" hides every control for a clean look at the model; a button that fades while the pointer is still, or H, brings them back.
export default function ModelView({layout, max, onMax, split, foldMode, onFoldMode, bare, onBare}: Props) {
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
  const [shared, setShared] = useState<Shared>({saved: [], hidden: []});
  const saved = shared.saved, gone = shared.hidden; // views saved on the site, and built-in views deleted from the menu
  const [listErr, setListErr] = useState(false);
  const [pass, setPass] = useState<string | null>(loadPass); // the edit passcode, once accepted
  const [unlocking, setUnlocking] = useState<string | null>(null); // the passcode being typed
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(''); // what went wrong with the last change
  const edits = useRef(0); // changes made so far: a list fetched before the latest one is stale
  const [ask, setAsk] = useState(''); // the view whose delete is waiting for a yes
  const [naming, setNaming] = useState<string | null>(null); // the name being typed for a view to save
  const [peek, setPeek] = useState(false); // with the interface hidden: its way back is showing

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
  // The views menu closes on a click outside it or on Esc (which first backs out of a delete or a name half typed).
  useEffect(() => {
    if (!menu) { setAsk(''); setNaming(null); setUnlocking(null); setNote(''); return; }
    const onDown = (e: PointerEvent) => { if (!menuRef.current?.contains(e.target as Node)) setMenu(false); };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      if (ask || naming !== null || unlocking !== null) { setAsk(''); setNaming(null); setUnlocking(null); } else setMenu(false);
    };
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('pointerdown', onDown); document.removeEventListener('keydown', onKey); };
  }, [menu, ask, naming, unlocking]);
  // The shared list: when the page opens, and again each time the menu does, for changes made elsewhere.
  const fetched = useRef(false);
  useEffect(() => {
    if (fetched.current && !menu) return;
    fetched.current = true;
    const at = edits.current;
    let live = true;
    fetchShared().then(s => { if (live && at === edits.current) { setShared(s); setListErr(false); } }, () => { if (live) setListErr(true); });
    return () => { live = false; };
  }, [menu]);
  const hide = (on: boolean) => { if (on) { setMenu(false); setSettings(false); setCars(false); } onBare(on); };
  // H hides the interface and brings it back; Esc brings it back too. Not while typing, nor behind the sheets.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || !rootRef.current?.getClientRects().length) return;
      const t = e.target;
      if (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement || t instanceof HTMLSelectElement) return;
      if (e.code === 'KeyH') hide(!bare); else if (e.code === 'Escape' && bare) hide(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });
  // With the interface hidden, the button that brings it back shows for a moment, then fades: a
  // mouse moving (not dragging the model round) or a tap shows it again.
  useEffect(() => {
    if (!bare) return;
    const root = rootRef.current!;
    let timer = 0, sx = 0, sy = 0;
    const show = () => { setPeek(true); clearTimeout(timer); timer = window.setTimeout(() => setPeek(false), 2600); };
    const onMove = (e: PointerEvent) => { if (e.pointerType === 'mouse' && e.buttons === 0) show(); };
    const onDown = (e: PointerEvent) => { sx = e.clientX; sy = e.clientY; };
    const onUp = (e: PointerEvent) => { if (Math.hypot(e.clientX - sx, e.clientY - sy) < 8) show(); };
    show();
    root.addEventListener('pointermove', onMove); root.addEventListener('pointerdown', onDown); root.addEventListener('pointerup', onUp);
    return () => {
      clearTimeout(timer); setPeek(false);
      root.removeEventListener('pointermove', onMove); root.removeEventListener('pointerdown', onDown); root.removeEventListener('pointerup', onUp);
    };
  }, [bare]);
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
  // a phone upright has no room in the dock for one more button: there "Hide interface" sits in the display settings
  const tight = narrow && box.w < 480;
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
  // A view by its key: a built-in view's name, or a saved view's id. A saved view brings its level cut with it.
  const view = (key: string) => {
    const mine = saved.find(v => savedKey(v) === key);
    if (mine) setCut(Math.min(Math.max(mine.cut, 1), MAX_CUT));
    else if (key === 'Plan' && cut >= MAX_CUT) setCut(5);
    else if (key !== 'Plan' && cut < MAX_CUT) setCut(MAX_CUT);
    setCurrent(key);
    setMenu(false);
    eng.current?.view(mine ?? key);
  };
  const keys = mode === 'walk'
    ? ['W A S D walk', 'Shift run', 'F fly', 'Drag to look', 'Esc exit']
    : ['W A S D fly', 'E / Q up and down', 'Shift fast', 'F walk', 'Drag to look', 'Esc exit'];
  const cams = snap?.cameras ?? [];
  const kept = (n: string) => !gone.includes(n);
  const top = ['Overview', 'Plan'].filter(kept);
  const tour = TOUR.map(n => cams.find(c => c.name === n)).filter(c => !!c).filter(c => kept(c.name));
  const rest = cams.filter(c => !TOUR.includes(c.name) && kept(c.name));
  const order = [...top, ...saved.map(savedKey), ...tour.map(c => c.name), ...rest.map(c => c.name)];
  // after the view on screen is deleted there is no current one: step from the ends
  const step = (d: number) => { const i = order.indexOf(current); view(order[i < 0 ? (d > 0 ? 0 : order.length - 1) : (i + d + order.length) % order.length]); };
  // a saved view deleted elsewhere while on screen has no name left: the menu button says Views
  const nameOf = (key: string) => saved.find(v => savedKey(v) === key)?.name ?? (key.startsWith('saved:') ? 'Views' : label(key));
  // deleted built-in views that this model still has, to offer back
  const lost = gone.filter(n => n === 'Plan' || cams.some(c => c.name === n));
  const why = (err: unknown) => (err instanceof EditError && err.status === 401 ? 'Wrong passcode.'
    : err instanceof EditError && err.status === 503 ? 'Editing is not set up on the server yet.'
    : err instanceof EditError && err.message ? `${err.message}.` : 'Could not reach the server.');
  // Each change goes to the server, which answers with the whole list after it.
  const send = async (e: Edit) => {
    if (!pass) return null;
    setBusy(true); setNote('');
    edits.current++;
    try { const s = await editShared(e, pass); setShared(s); return s; }
    catch (err) {
      // the passcode was changed on the server: lock, and ask for the new one
      if (err instanceof EditError && err.status === 401) { storePass(null); setPass(null); setAsk(''); setNaming(null); setNote('The passcode has changed. Unlock again to edit.'); }
      else setNote(`Not saved: ${why(err)}`);
      return null;
    } finally { setBusy(false); }
  };
  const remove = async (key: string) => {
    setAsk('');
    const mine = saved.find(v => savedKey(v) === key);
    if (await send(mine ? {op: 'delete', id: mine.id} : {op: 'hide', name: key}) && current === key) setCurrent('');
  };
  const restore = () => void send({op: 'restore'});
  const save = async () => {
    const name = (naming ?? '').trim().slice(0, NAME_MAX), e = eng.current;
    if (!name || !e) return;
    // walking shows the whole building whatever the cut is set to, so that is what is saved
    const s = await send({op: 'save', view: {...e.pose(), name, cut: mode === 'walk' ? MAX_CUT : cut}});
    if (s?.id) { setCurrent(`saved:${s.id}`); setNaming(null); }
  };
  const unlock = async () => {
    const p = (unlocking ?? '').trim();
    if (!p) return;
    setBusy(true); setNote('');
    edits.current++;
    try { setShared(await editShared({op: 'check'}, p)); storePass(p); setPass(p); setUnlocking(null); }
    catch (err) { setNote(why(err)); }
    finally { setBusy(false); }
  };
  const lock = () => { storePass(null); setPass(null); setAsk(''); setNaming(null); setNote(''); };
  // One line of the menu: the view, and its bin (Overview, the way home, has none). The bin asks first, in the line itself.
  const item = (key: string) => {
    const name = nameOf(key);
    if (ask === key) return <div key={key} className="md-menu-ask" role="group" aria-label={`Delete ${name}?`}>
      <span>Delete “{name}”?</span>
      <div>
        <button type="button" className="md-menu-no" onClick={() => setAsk('')}>Cancel</button>
        <button type="button" className="md-menu-yes" autoFocus disabled={busy} onClick={() => void remove(key)}>Delete</button>
      </div>
    </div>;
    return <div key={key} className="md-menu-row">
      <button type="button" role="menuitemradio" aria-checked={current === key} className={current === key ? 'on' : ''} onClick={() => view(key)}>{name}</button>
      {pass && key !== 'Overview' && <button type="button" className="md-menu-del" aria-label={`Delete ${name}`} title="Delete this view" onClick={() => { setAsk(key); setNaming(null); }}>{TRASH}</button>}
    </div>;
  };

  const cls = ['md', compact && 'compact', narrow && 'narrow', layout.touch && 'touch', bare && 'bare'].filter(Boolean).join(' ');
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

    {snap?.plan && !split && box.w > 0 && <Minimap viewer={eng.current} plan={snap.plan} width={mapW} hidden={bare || !(mapOn || foldUp) || (current === 'Plan' && mode === 'orbit')} />}

    {bare && <button type="button" className={peek ? 'md-show peek' : 'md-show'} onClick={() => hide(false)} aria-label="Show the interface">
      <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={EYE} /><circle cx="8" cy="8" r="2" /></svg>
      <span>Show interface</span>{!layout.touch && <kbd>H</kbd>}
    </button>}

    <div className="md-dock">
    <div className="md-views" ref={menuRef} role="group" aria-label="Views">
      <button type="button" className="md-step" aria-label="Previous view" title="Previous view" onClick={() => step(-1)}>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M7.5 2.5 4 6l3.5 3.5" /></svg>
      </button>
      <button type="button" className={menu ? 'md-views-btn on' : 'md-views-btn'} aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu(o => !o)} title="Choose a view">
        <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round"><path d="M1.5 5.5h2.2l1.3-2h6l1.3 2h2.2v8h-13z" /><circle cx="8" cy="9.2" r="2.4" /></svg>
        <span>{current ? nameOf(current) : 'Views'}</span>
        <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M2 6.5 5 3.5l3 3" /></svg>
      </button>
      <button type="button" className="md-step" aria-label="Next view" title="Next view" onClick={() => step(1)}>
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d="M4.5 2.5 8 6 4.5 9.5" /></svg>
      </button>
      {menu && <div className="md-menu" role="menu" aria-label="Views">
        <div className="md-menu-list">
          <div className="md-menu-group">{top.map(item)}</div>
          {saved.length > 0 && <>
            <span className="md-menu-label">Saved</span>
            <div className="md-menu-group">{saved.map(v => item(savedKey(v)))}</div>
          </>}
          {tour.length > 0 && <>
            <span className="md-menu-label">Walk-through</span>
            <div className="md-menu-group">{tour.map(c => item(c.name))}</div>
          </>}
          {rest.length > 0 && <>
            <span className="md-menu-label">More</span>
            <div className="md-menu-group">{rest.map(c => item(c.name))}</div>
          </>}
        </div>
        <div className="md-menu-save">
          {!pass
            ? unlocking === null
              ? <button type="button" className="md-menu-add md-menu-unlock" onClick={() => { setUnlocking(''); setNote(''); }}>{LOCK}<span>Edit views</span></button>
              : <form onSubmit={e => { e.preventDefault(); void unlock(); }}>
                <input type="password" autoFocus value={unlocking} placeholder="Passcode" aria-label="Passcode to edit the views" autoComplete="current-password" enterKeyHint="go"
                  onChange={e => setUnlocking(e.target.value)} />
                <button type="submit" className="md-menu-yes" disabled={busy || !unlocking.trim()}>Unlock</button>
                <button type="button" className="md-menu-no" onClick={() => { setUnlocking(null); setNote(''); }}>Cancel</button>
              </form>
            : naming === null
              ? <>
                <button type="button" className="md-menu-add" disabled={!snap?.ready || busy} onClick={() => { setNaming(nextName(saved.map(v => v.name))); setAsk(''); setNote(''); }}>
                  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M8 3v10M3 8h10" /></svg>
                  <span>Save this view</span>
                </button>
                <div className="md-menu-links">
                  {lost.length > 0 ? <button type="button" disabled={busy} onClick={restore}>Bring back {lost.length} deleted {lost.length === 1 ? 'view' : 'views'}</button> : <span />}
                  <button type="button" onClick={lock} title="Stop editing on this browser">{LOCK}<span>Lock</span></button>
                </div>
              </>
              : <form onSubmit={e => { e.preventDefault(); void save(); }}>
                <input type="text" autoFocus value={naming} maxLength={NAME_MAX} placeholder="Name this view" aria-label="Name for this view" autoComplete="off" enterKeyHint="done"
                  onChange={e => setNaming(e.target.value)} onFocus={e => e.currentTarget.select()} />
                <button type="submit" className="md-menu-yes" disabled={busy || !naming.trim()}>Save</button>
                <button type="button" className="md-menu-no" onClick={() => setNaming(null)}>Cancel</button>
              </form>}
          {note && <p className="md-menu-note" role="alert">{note}</p>}
          {listErr && !note && <p className="md-menu-note">Could not load the saved views.</p>}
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
        {!tight && <button type="button" aria-label="Hide the interface" title={layout.touch ? 'Hide the interface' : 'Hide the interface (H)'} onClick={() => hide(true)}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><path d={EYE} /><circle cx="8" cy="8" r="2" /><path d="M2.5 2.5l11 11" /></svg>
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
          {tight && <button type="button" className="md-pop-btn" onClick={() => hide(true)}>
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={EYE} /><circle cx="8" cy="8" r="2" /><path d="M2.5 2.5l11 11" /></svg>
            <span>Hide interface</span>
          </button>}
        </div>}
      </div>
    </div>
    </div>
  </div>
  {split && snap?.plan && <MapPanel viewer={eng.current} plan={snap.plan} />}
  </div>;
}
