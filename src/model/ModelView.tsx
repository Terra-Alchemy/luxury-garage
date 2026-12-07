import {useEffect, useRef, useState} from 'react';
import {AframeViewer, WALK_FOV, type Mode, type Snapshot} from './viewer.ts';
import Garage from './Garage.tsx';
import {FLY_SPEED} from './walk.ts';
import Minimap from './Minimap.tsx';

const FT = 0.3048;
const MAX_CUT = 32;
const CUTS: [string, number][] = [['Plan', 5], ['Loft', 12], ['Off', MAX_CUT]];
const ftIn = (m: number) => { const i = Math.round(m / 0.0254); return `${Math.floor(i / 12)}'-${i % 12}"`; };
// The Blender cameras worth a button, in the order of a walk through the building.
const TOUR = ['gable 3-4', 'gable elevation', 'long side', 'doors', 'lounge', 'lounge interior', 'glass run', 'linear planter', 'coffee table',
  'chair 3/4', 'library', 'kitchen', 'bays interior', 'lift', 'work zone', 'storage wall', 'olive', 'skylight roof', 'door ram'];
const label = (n: string) => n.charAt(0).toUpperCase() + n.slice(1);
// The cars are downloaded models (CC BY 4.0), painted in Blender: credited as their licence asks.
const CREDITS: [string, string, string][] = [
  ['Porsche 911 GT3 (992)', 'sohyalebret', 'https://sketchfab.com/3d-models/porsche-911-gt3-2022-39df8be273464c6980171f5758bfde97'],
  ['Porsche 911 Reimagined by Singer', 'weecheehong', 'https://sketchfab.com/3d-models/porsche-911-singer-30a53572d4384db88831b5198fe470d1'],
  ['Porsche 911 Turbo (930, 1975)', 'lionsharp', 'https://sketchfab.com/3d-models/free-1975-porsche-911-930-turbo-8568d9d14a994b9cae59499f0dbed21e'],
  ['Porsche 911 (classic)', 'PapaX007', 'https://sketchfab.com/3d-models/porsche-911-5eb2c59dd6f24b56af57d3e9fc29bf14'],
  ['Porsche 911 (1964)', 'tonielpro520', 'https://sketchfab.com/3d-models/1964-porsche-911-ab60b9e064e645ab96aeabe7772e4d49'],
];

// The 3D view and its controls: navigation, views, level cut and display settings along the
// bottom, and a side panel listing the views from the Blender study.
export default function ModelView() {
  const hostRef = useRef<HTMLDivElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const eng = useRef<AframeViewer | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const narrow = () => window.innerWidth < 800;
  const [panel, setPanel] = useState(() => !narrow());
  const [cut, setCut] = useState(MAX_CUT);
  const [ev, setEv] = useState(0);
  const [refl, setRefl] = useState(1);
  const [flySpeed, setFlySpeed] = useState(FLY_SPEED);
  const [walkFov, setWalkFov] = useState(WALK_FOV);
  const [settings, setSettings] = useState(false);
  const [cars, setCars] = useState(false);
  const [full, setFull] = useState(false);
  const [current, setCurrent] = useState('Overview');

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
  const toggleFull = () => { if (document.fullscreenElement) void document.exitFullscreen(); else void rootRef.current?.requestFullscreen().catch(() => {}); };

  const mode = snap?.mode ?? 'orbit';
  const view = (name: string) => {
    if (name === 'Plan' && cut >= MAX_CUT) setCut(5);
    else if (name !== 'Plan' && cut < MAX_CUT) setCut(MAX_CUT);
    setCurrent(name);
    if (narrow()) setPanel(false); // on a phone the panel covers the model
    eng.current?.view(name);
  };
  const keys = mode === 'walk'
    ? ['W A S D walk', 'Shift run', 'F fly', 'Drag to look', 'Esc exit']
    : ['W A S D fly', 'E / Q up and down', 'Shift fast', 'F walk', 'Drag to look', 'Esc exit'];
  const cams = snap?.cameras ?? [];
  const tour = TOUR.map(n => cams.find(c => c.name === n)).filter(c => !!c);
  const rest = cams.filter(c => !TOUR.includes(c.name));

  return <div className="md" ref={rootRef}>
    <div className="md-canvas" ref={hostRef} />
    {mode !== 'orbit' && <div className="md-keys">{keys.map(k => <span key={k}>{k}</span>)}</div>}

    {snap && !snap.ready && <div className="md-bake" role="status">
      {snap.error
        ? <span>Could not load the model: {snap.error}</span>
        : <><span>Loading the model</span><i><b style={{width: `${Math.round(snap.loaded * 100)}%`}} /></i><em>{Math.round(snap.loaded * 100)}%</em></>}
    </div>}

    <aside className={panel ? 'gp' : 'gp closed'} aria-label="Views">
      <button type="button" className="gp-toggle" onClick={() => setPanel(o => !o)} aria-expanded={panel} title={panel ? 'Hide panel' : 'Show panel'}>
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d={panel ? 'M9 3 5 7l4 4' : 'M5 3l4 4-4 4'} /></svg>
      </button>
      {panel && <div className="gp-body">
        <header className="gp-head">
          <span className="kicker">A-frame study</span>
          <h2>Views</h2>
          <p>The cameras from the Blender study. The light is baked in Cycles{snap?.samples ? ` (up to ${snap.samples.toLocaleString()} samples)` : ''}: the afternoon sun from the south-west, the sky, and the pendants inside, with the light they bounce. Pick a view, then drag to look around it, or walk in.</p>
        </header>
        <nav className="gp-views">
          {['Overview', 'Plan'].map(n => <button key={n} type="button" className={current === n ? 'on' : ''} onClick={() => view(n)}>{n}</button>)}
          {tour.map(c => <button key={c.name} type="button" className={current === c.name ? 'on' : ''} onClick={() => view(c.name)}>{label(c.name)}</button>)}
        </nav>
        {rest.length > 0 && <details className="gp-more">
          <summary>More views</summary>
          <nav className="gp-views">{rest.map(c => <button key={c.name} type="button" className={current === c.name ? 'on' : ''} onClick={() => view(c.name)}>{label(c.name)}</button>)}</nav>
        </details>}
        <details className="gp-more">
          <summary>Credits</summary>
          <ul className="gp-credits">
            {CREDITS.map(([car, by, url]) => <li key={url}>{car}: model by <a href={url} target="_blank" rel="noreferrer">{by}</a>, CC BY 4.0, repainted</li>)}
            <li>Plants from Quixel Megascans.</li>
          </ul>
        </details>
      </div>}
    </aside>
    {snap?.plan && <Minimap viewer={eng.current} plan={snap.plan} hidden={current === 'Plan' && mode === 'orbit'} />}

    <div className="md-bar" role="toolbar" aria-label="3D view controls">
      <div className="md-seg" role="group" aria-label="Navigation">
        {(['orbit', 'walk', 'fly'] as Mode[]).map(m => <button key={m} type="button" disabled={!snap?.ready} className={mode === m ? 'on' : ''} aria-pressed={mode === m} onClick={() => eng.current?.setMode(m)}>{{orbit: 'Orbit', walk: 'Walk', fly: 'Fly'}[m]}</button>)}
      </div>
      <div className="md-seg" role="group" aria-label="Views">
        {['Overview', 'Plan'].map(n => <button key={n} type="button" onClick={() => view(n)}>{n}</button>)}
      </div>
      <div className="md-cut" role="group" aria-label="Level cut">
        <span>Cut <b>{cut >= MAX_CUT ? 'Off' : ftIn(cut * FT)}</b></span>
        <input type="range" min={1} max={MAX_CUT} step={0.5} value={cut} disabled={mode === 'walk'} onChange={e => setCut(Number(e.target.value))} aria-label="Level cut height" />
        <div className="md-seg">
          {CUTS.map(([name, h]) => <button key={name} type="button" disabled={mode === 'walk'} className={cut === h ? 'on' : ''} onClick={() => setCut(h)}>{name}</button>)}
        </div>
      </div>
      <div className="md-more">
        {document.fullscreenEnabled && <button type="button" className={full ? 'on' : ''} aria-pressed={full} aria-label={full ? 'Exit full screen' : 'Full screen'} title={full ? 'Exit full screen (Esc)' : 'Full screen'} onClick={toggleFull}>
          {full
            ? <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><path d="M6 2v4H2M10 2v4h4M6 14v-4H2M10 14v-4h4" /></svg>
            : <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round"><path d="M2 6V2h4M14 6V2h-4M2 10v4h4M14 10v4h-4" /></svg>}
        </button>}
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
  </div>;
}
