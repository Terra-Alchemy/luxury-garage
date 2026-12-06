import {useEffect, useMemo, useRef, useState} from 'react';
import {CARS} from './cars.ts';
import {DF_RAMP, GarageEngine, GLAZING, type Mode, type Preset, type Snapshot} from './engine.ts';
import {D, FT, H, LIFT, LIFT_TOP_RAISED, PARAPET, ROOF, W, ftIn} from './layout.ts';
import {DETAILED} from './detailed.ts';
import Minimap, {type MapCar, type MapFeed} from './Minimap.tsx';
import {DAYS, FACING, hourLabel, type Day, type Facing} from './sun.ts';
import {FLY_SPEED} from './walk.ts';

type Tab = 'cars' | 'lifts' | 'daylight';
const MAX_CUT = Math.ceil(((H + ROOF + PARAPET) / FT) * 2) / 2;
const CUTS: [string, number][] = [['Plan', 5], ['Lifts', 9], ['High', 13.5], ['Off', MAX_CUT]];
const m2 = (a: number) => `${Math.round(a)} m² (${Math.round(a / FT / FT).toLocaleString()} sf)`;

// The 3D view and its controls: the Mesa Townhomes toolbar (navigation, views, level cut, display
// settings) along the bottom, and a side panel for the garage: the cars, the lifts, the daylight.
export default function ModelView() {
  const hostRef = useRef<HTMLDivElement>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const eng = useRef<GarageEngine | null>(null);
  const mapFeed = useRef<MapFeed | null>(null);
  const [snap, setSnap] = useState<Snapshot | null>(null);
  const [tab, setTab] = useState<Tab>('cars');
  const [panel, setPanel] = useState(true);
  const [cut, setCut] = useState(13.5);
  const [edges, setEdges] = useState(true);
  const [baked, setBaked] = useState(true);
  const [ev, setEv] = useState(0);
  const [autoEV, setAutoEV] = useState(true);
  const [flySpeed, setFlySpeed] = useState(FLY_SPEED);
  const [settings, setSettings] = useState(false);
  const [full, setFull] = useState(false);
  const [animate, setAnimate] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [tags, setTags] = useState(false);
  const [dims, setDims] = useState(false);
  const [dfOn, setDfOn] = useState(false);
  const [day, setDay] = useState<Day>('mar');
  const [hour, setHour] = useState(15);
  const [facing, setFacing] = useState<Facing>('S');
  const [lat, setLat] = useState(33.4);

  useEffect(() => {
    const e = new GarageEngine(hostRef.current!, setSnap, v => mapFeed.current?.(v));
    eng.current = e;
    if (import.meta.env.DEV) (window as unknown as {garage: GarageEngine}).garage = e;
    return () => { e.dispose(); eng.current = null; };
  }, []);
  useEffect(() => { eng.current?.setCut(cut >= MAX_CUT ? null : cut * FT); }, [cut]);
  useEffect(() => { eng.current?.setEdges(edges); }, [edges]);
  useEffect(() => { eng.current?.setBaked(baked); }, [baked]);
  useEffect(() => { eng.current?.setExposure(ev); }, [ev]);
  useEffect(() => { eng.current?.setAutoEV(autoEV); }, [autoEV]);
  useEffect(() => { eng.current?.setFlySpeed(flySpeed); }, [flySpeed]);
  useEffect(() => { eng.current?.setAnimate(animate); }, [animate]);
  useEffect(() => { eng.current?.setSpeed(speed); }, [speed]);
  useEffect(() => { eng.current?.setTags(tags); }, [tags]);
  useEffect(() => { eng.current?.setDims(dims); }, [dims]);
  useEffect(() => { eng.current?.setDF(dfOn); }, [dfOn]);
  useEffect(() => { eng.current?.setSun({day: DAYS[day].n, hour, facing: FACING[facing], lat}); }, [day, hour, facing, lat]);
  useEffect(() => {
    const onFull = () => setFull(document.fullscreenElement === rootRef.current);
    document.addEventListener('fullscreenchange', onFull);
    return () => document.removeEventListener('fullscreenchange', onFull);
  }, []);
  const toggleFull = () => { if (document.fullscreenElement) void document.exitFullscreen(); else void rootRef.current?.requestFullscreen().catch(() => {}); };

  const mode = snap?.mode ?? 'orbit';
  const view = (p: Preset) => {
    if (p === 'top' && cut >= MAX_CUT) setCut(9);
    if (p === 'inside') setCut(MAX_CUT); // inside, the roof is the point: daylight through it
    eng.current?.view(p);
  };
  const keys = mode === 'walk'
    ? ['W A S D walk', 'Shift run', 'F fly', 'Drag to look', 'Esc exit']
    : ['W A S D fly', 'E / Q up and down', 'Shift fast', 'F walk', 'Drag to look', 'Esc exit'];
  const mapCars: MapCar[] = useMemo(() => CARS.map(c => ({id: c.id, bay: c.bay, upper: c.level === 'upper', L: c.L, W: c.W, inside: !!snap?.inside[c.id]})), [snap?.inside]);

  return <div className="md" ref={rootRef}>
    <div className="md-canvas" ref={hostRef} />
    {mode !== 'orbit' && <div className="md-keys">{keys.map(k => <span key={k}>{k}</span>)}</div>}

    <aside className={panel ? 'gp' : 'gp closed'} aria-label="Garage">
      <button type="button" className="gp-toggle" onClick={() => setPanel(o => !o)} aria-expanded={panel} title={panel ? 'Hide panel' : 'Show panel'}>
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"><path d={panel ? 'M9 3 5 7l4 4' : 'M5 3l4 4-4 4'} /></svg>
      </button>
      {panel && <>
        <nav className="gp-tabs" role="tablist">
          {(['cars', 'lifts', 'daylight'] as Tab[]).map(t => <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{{cars: 'Cars', lifts: 'Lifts', daylight: 'Daylight'}[t]}</button>)}
        </nav>
        <div className="gp-body">
          {tab === 'cars' && <CarsTab snap={snap} eng={eng.current} animate={animate} setAnimate={setAnimate} speed={speed} setSpeed={setSpeed} tags={tags} setTags={setTags} />}
          {tab === 'lifts' && <LiftsTab snap={snap} eng={eng.current} dims={dims} setDims={setDims} />}
          {tab === 'daylight' && <DaylightTab snap={snap} {...{day, setDay, hour, setHour, facing, setFacing, lat, setLat, baked, setBaked, ev, setEv, autoEV, setAutoEV, dfOn, setDfOn}} />}
        </div>
      </>}
    </aside>

    {snap && !snap.ready && <div className="md-bake" role="status">
      <span>Baking daylight</span><i><b style={{width: `${Math.round(snap.bake * 100)}%`}} /></i><em>{Math.round(snap.bake * 100)}%</em>
    </div>}

    <div className="md-bar" role="toolbar" aria-label="3D view controls">
      <div className="md-seg" role="group" aria-label="Navigation">
        {(['orbit', 'walk', 'fly'] as Mode[]).map(m => <button key={m} type="button" className={mode === m ? 'on' : ''} aria-pressed={mode === m} onClick={() => eng.current?.setMode(m)}>{{orbit: 'Orbit', walk: 'Walk', fly: 'Fly'}[m]}</button>)}
      </div>
      <div className="md-seg" role="group" aria-label="Views">
        {(['inside', 'iso', 'front', 'top'] as Preset[]).map(p => <button key={p} type="button" onClick={() => view(p)}>{{inside: 'Inside', iso: 'Iso', front: 'Front', top: 'Top'}[p]}</button>)}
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
        <button type="button" className={settings ? 'on' : ''} aria-expanded={settings} aria-label="Display settings" onClick={() => setSettings(o => !o)}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round"><path d="M2 4.5h7M12 4.5h2M2 11.5h2M7 11.5h7" /><circle cx="10.5" cy="4.5" r="1.5" /><circle cx="5.5" cy="11.5" r="1.5" /></svg>
        </button>
        {settings && <div className="md-pop">
          <label className="md-toggle"><input type="checkbox" checked={edges} onChange={e => setEdges(e.target.checked)} /> Linework</label>
          <label className="md-toggle"><input type="checkbox" checked={baked} onChange={e => setBaked(e.target.checked)} /> Baked daylight</label>
          <label className="md-field">
            <span>Exposure <b>{ev > 0 ? '+' : ''}{ev.toFixed(1)} EV</b></span>
            <input type="range" min={-2} max={3} step={0.1} value={ev} onChange={e => setEv(Number(e.target.value))} aria-label="Exposure" />
          </label>
          <label className="md-field">
            <span>Fly speed <b>{flySpeed.toFixed(2).replace(/0$/, '')} m/s</b></span>
            <input type="range" min={0.25} max={6} step={0.25} value={flySpeed} onChange={e => setFlySpeed(Number(e.target.value))} aria-label="Fly speed" />
          </label>
        </div>}
      </div>
    </div>
    {eng.current && <Minimap feed={mapFeed} plan={eng.current.plan} cars={mapCars} visible />}
  </div>;
}

type Eng = GarageEngine | null;

function CarsTab({snap, eng, animate, setAnimate, speed, setSpeed, tags, setTags}: {snap: Snapshot | null; eng: Eng; animate: boolean; setAnimate: (v: boolean) => void; speed: number; setSpeed: (v: number) => void; tags: boolean; setTags: (v: boolean) => void}) {
  const count = snap ? Object.values(snap.cars).filter(Boolean).length : 8;
  return <>
    <header className="gp-head">
      <span className="kicker">Collection</span>
      <h2>{count} of 8 cars</h2>
      <p>Each bay stacks two: one on a four-post lift, one parked under it. Switch a car off and it drives out; on, and it comes back, with the lift and door working in the right order.</p>
      <div className="gp-actions">
        <button type="button" onClick={() => eng?.allCars(true)}>All in</button>
        <button type="button" onClick={() => eng?.allCars(false)}>All out</button>
        <button type="button" onClick={() => eng?.demo()} title="Every bay: both cars out, then back in">Run a cycle</button>
      </div>
    </header>
    {[1, 2, 3, 4].map(bay => {
      const b = snap?.bays[bay - 1];
      return <section key={bay} className="gp-bay">
        <div className="gp-bay-head"><b>Bay {bay}</b><span className={b?.status ? 'busy' : ''}>{b?.status ?? (b && b.lift > LIFT.rise - 0.01 ? 'Lift up' : b && b.lift < 0.01 ? 'Lift down' : '')}</span></div>
        {CARS.filter(c => c.bay === bay).sort((a, z) => (a.level === 'upper' ? -1 : z.level === 'upper' ? 1 : 0)).map(c => {
          const on = snap?.cars[c.id] ?? true;
          const options = DETAILED.filter(d => d.slot === c.id);
          const v = snap?.variants[c.id] ?? null, d = options.find(o => o.id === v);
          return <div key={c.id} className={on ? 'gp-car on' : 'gp-car'}>
            <input type="checkbox" className="sw" checked={on} aria-label={`${c.make} ${c.model}`} onChange={e => eng?.setCar(c.id, e.target.checked)} />
            <span>
              <b>{d?.make ?? c.make} <em>{d?.model ?? c.model}</em></b>
              <small>{c.level === 'upper' ? 'On the lift' : 'Under the lift'} · {ftIn(c.L)} long · {ftIn(c.H)} tall</small>
              <small className="note">{c.note}</small>
              {options.length > 0 && <label className="gp-model">
                <span>Model</span>
                <select value={v ?? ''} disabled={!!snap?.loading} onChange={e => void eng?.setVariant(c.id, e.target.value || null)}>
                  <option value="">Massing ({c.model})</option>
                  {options.map(o => <option key={o.id} value={o.id}>{o.make} {o.model}, detailed</option>)}
                </select>
                {snap?.loading && options.some(o => o.id === snap.loading) && <small>Loading…</small>}
              </label>}
              {d && <small className="gp-credit">Model by <a href={d.url} target="_blank" rel="noreferrer">{d.author}</a>, {d.license}</small>}
            </span>
          </div>;
        })}
      </section>;
    })}
    <div className="gp-opts">
      <label className="md-toggle"><input type="checkbox" checked={animate} onChange={e => setAnimate(e.target.checked)} /> Drive in and out</label>
      <label className="md-field"><span>Speed <b>{speed}×</b></span><input type="range" min={0.5} max={4} step={0.5} value={speed} onChange={e => setSpeed(Number(e.target.value))} /></label>
      <label className="md-toggle"><input type="checkbox" checked={tags} onChange={e => setTags(e.target.checked)} /> Name tags</label>
    </div>
  </>;
}

function LiftsTab({snap, eng, dims, setDims}: {snap: Snapshot | null; eng: Eng; dims: boolean; setDims: (v: boolean) => void}) {
  return <>
    <header className="gp-head">
      <span className="kicker">Rotary Direct Lift · Pro Park 9 Plus</span>
      <h2>One per bay</h2>
      <p>9,000 lb four-post parking lifts, ALI Gold certified, on a 115 V plug. A car drives straight onto the runways; the one below parks between the columns. The power unit and the single-point lock release are on the front-left column, and drip trays under the runways keep the car below clean.</p>
    </header>
    <dl className="gp-spec">
      <div><dt>Maximum rise</dt><dd>{ftIn(LIFT_TOP_RAISED)}</dd></div>
      <div><dt>Clear under runways</dt><dd>{ftIn(LIFT.rise)}</dd></div>
      <div><dt>Ceiling</dt><dd>{ftIn(H)}</dd></div>
      <div><dt>Between columns</dt><dd>{ftIn(LIFT.postX * 2 - LIFT.post)}</dd></div>
      <div><dt>Columns</dt><dd>{ftIn(LIFT.postH)} tall</dd></div>
      <div><dt>Runways</dt><dd>{ftIn(LIFT.runW)} wide, {ftIn(LIFT.runC * 2 - LIFT.runW)} apart</dd></div>
    </dl>
    <section className="gp-bay">
      {[0, 1, 2, 3].map(i => {
        const b = snap?.bays[i];
        const y = b?.lift ?? LIFT.rise;
        return <div key={i} className="gp-lift">
          <b>Bay {i + 1}</b>
          <i><b style={{height: `${(y / LIFT.rise) * 100}%`}} /></i>
          <span>{b?.status ?? (y > LIFT.rise - 0.01 ? 'Up, locked' : y < 0.01 ? 'Down' : ftIn(y))}</span>
          <div className="md-seg">
            <button type="button" disabled={!b || y > LIFT.rise - 0.01} onClick={() => eng?.liftTo(i, true)}>Raise</button>
            <button type="button" disabled={!b || y < 0.01 || b.lowerIn} title={b?.lowerIn ? 'The car parked underneath has to drive out first' : undefined} onClick={() => eng?.liftTo(i, false)}>Lower</button>
          </div>
        </div>;
      })}
      <div className="gp-actions">
        <button type="button" onClick={() => eng?.allLifts(true)}>Raise all</button>
        <button type="button" onClick={() => eng?.allLifts(false)}>Lower empty bays</button>
      </div>
    </section>
    <div className="gp-opts"><label className="md-toggle"><input type="checkbox" checked={dims} onChange={e => setDims(e.target.checked)} /> Clearance dimensions</label></div>
    <section className="gp-notes">
      <h3>Installation</h3>
      <ul>
        <li>Each post on a 15" square base plate, four ⅝" wedge anchors into the slab. Slab 6" min., 4,000 psi, no joints under a plate.</li>
        <li>Posts sit on the bay lines with 2'-6" walkways between neighbouring lifts; the slab joints follow the same lines.</li>
        <li>Power unit on the front-left post, 220 V single phase; hydraulic hose to the cylinder under the left runway. Cables run from the cross-beams over sheaves at the post tops.</li>
        <li>Lock ladders on every post: the lift parks on the locks, not the hydraulics. Approach ramps flip up as wheel stops once it leaves the floor.</li>
        <li>Drip trays between the runways keep the car below clean. Door openers are jackshaft (wall) units with high-lift track, so the ceiling stays clear above the lifts.</li>
      </ul>
    </section>
  </>;
}

type DayProps = {
  snap: Snapshot | null; day: Day; setDay: (d: Day) => void; hour: number; setHour: (h: number) => void; facing: Facing; setFacing: (f: Facing) => void;
  lat: number; setLat: (v: number) => void; baked: boolean; setBaked: (v: boolean) => void; ev: number; setEv: (v: number) => void;
  autoEV: boolean; setAutoEV: (v: boolean) => void; dfOn: boolean; setDfOn: (v: boolean) => void;
};
function DaylightTab(p: DayProps) {
  const {snap} = p, df = snap?.df;
  const up = (snap?.sun.alt ?? 0) > 0.5;
  const bearing = (a: number) => ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(a / 45) % 8];
  return <>
    <header className="gp-head">
      <span className="kicker">Daylight</span>
      <h2>Lit from above and all round</h2>
      <p>A 4'×8' skylight over every bay, a linear skylight washing the storage wall, clerestory ribbons on three sides and full-view glass doors.</p>
    </header>
    <dl className="gp-spec">
      <div><dt>Skylights</dt><dd>{m2(GLAZING.sky)}</dd></div>
      <div><dt>Clerestories</dt><dd>{m2(GLAZING.clere)}</dd></div>
      <div><dt>Door glass</dt><dd>{m2(GLAZING.doors)}</dd></div>
      <div><dt>Glazing to floor</dt><dd>{Math.round((GLAZING.total / GLAZING.floor) * 100)}%</dd></div>
    </dl>
    <section className="gp-sun">
      <h3>Sun</h3>
      <div className="md-seg wide">{(Object.keys(DAYS) as Day[]).map(d => <button key={d} type="button" className={p.day === d ? 'on' : ''} onClick={() => p.setDay(d)}>{DAYS[d].label}</button>)}</div>
      <label className="md-field"><span>Time <b>{hourLabel(p.hour)}</b></span><input type="range" min={5.5} max={19.5} step={0.25} value={p.hour} onChange={e => p.setHour(Number(e.target.value))} /></label>
      <div className="gp-row"><span>Doors face</span><div className="md-seg">{(Object.keys(FACING) as Facing[]).map(f => <button key={f} type="button" className={p.facing === f ? 'on' : ''} onClick={() => p.setFacing(f)}>{f}</button>)}</div></div>
      <label className="md-field"><span>Latitude <b>{p.lat.toFixed(1)}° N</b></span><input type="range" min={20} max={50} step={0.5} value={p.lat} onChange={e => p.setLat(Number(e.target.value))} /></label>
      <p className="gp-read">{up ? <>Sun {Math.round(snap!.sun.alt)}° up, from the {bearing(snap!.sun.az)} ({Math.round(snap!.sun.az)}°)</> : 'Sun below the horizon: sky light only'}</p>
    </section>
    <section className="gp-sun">
      <h3>Daylight factor</h3>
      <label className="md-toggle"><input type="checkbox" checked={p.dfOn} onChange={e => p.setDfOn(e.target.checked)} disabled={!snap?.ready} /> Show on the floor (2'-9" work plane, overcast sky)</label>
      {p.dfOn && <>
        <div className="gp-ramp">{DF_RAMP.map(([v, c]) => <span key={v} style={{background: `rgb(${c.join(',')})`}}>{v}%</span>)}</div>
        {snap?.dfBusy && <p className="gp-read">Measuring…</p>}
        {df && <dl className="gp-spec">
          <div><dt>Average</dt><dd>{df.mean.toFixed(1)}%</dd></div>
          <div><dt>Lowest</dt><dd>{df.min.toFixed(1)}%</dd></div>
          <div><dt>Floor at 2% or more</dt><dd>{Math.round(df.over2 * 100)}%</dd></div>
          <div><dt>Uniformity (lowest ÷ average)</dt><dd>{(df.min / df.mean).toFixed(2)}</dd></div>
        </dl>}
        <p className="gp-small">An average of 2% reads as daylit and 5% as brightly daylit: no electric light needed by day. Measured on an empty floor; the cars and lifts shade it in places.</p>
      </>}
    </section>
    <section className="gp-sun">
      <h3>Rendering</h3>
      <label className="md-toggle"><input type="checkbox" checked={p.baked} onChange={e => p.setBaked(e.target.checked)} /> Baked daylight</label>
      <label className="md-toggle"><input type="checkbox" checked={p.autoEV} onChange={e => p.setAutoEV(e.target.checked)} /> Brighter exposure inside</label>
      <label className="md-field"><span>Exposure <b>{p.ev > 0 ? '+' : ''}{p.ev.toFixed(1)} EV</b></span><input type="range" min={-2} max={3} step={0.1} value={p.ev} onChange={e => p.setEv(Number(e.target.value))} /></label>
      <p className="gp-small">{snap?.ready
        ? <>Baked here in your browser: {(snap.verts / 1000).toFixed(0)}k points, 32 sky rays each, three bounces, in {snap.bakeSec.toFixed(1)} s. The sun's bounce re-bakes when it moves.</>
        : 'Baking in your browser…'}</p>
    </section>
    <p className="gp-small">Garage {ftIn(W)} × {ftIn(D)}, {ftIn(H)} ceiling.</p>
  </>;
}
