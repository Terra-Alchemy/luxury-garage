import {useEffect, useRef, useState} from 'react';
import ModelView, {type FoldMode} from './model/ModelView.tsx';
import RenderingsView from './RenderingsView.tsx';
import {useLayout} from './layout.ts';

type Tab = 'model' | 'renderings' | 'sheets';
// #presentation was the sheets tab's first name: old links still open the sheets.
const fromHash = (): Tab => {
  if (location.hash === '#sheets' || location.hash === '#presentation') return 'sheets';
  if (location.hash === '#renderings') return 'renderings';
  return 'model';
};
const FOLD_KEY = 'garage.fold';

// Two tabs: the 3D model, and the drawing sheets (floor plan A-101 and elevations A-201, built by
// drawings/floor_plan.py into public/drawings/). The model stays mounted while the sheets are open
// so its loaded scene and camera survive; the sheets load the first time they are opened, and take
// the keyboard whenever they show, so the arrow keys page between sheets straight away.
//
// "max" gives the model the whole page: the site header steps aside and the tabs float over the view.
// It is the full screen of a phone whose browser has no Fullscreen API (iPhone Safari), and on a
// foldable's inside screen it is where the model starts, again at every turn of the phone.
//
// "bare" hides the interface altogether (the header, the tabs and every control over the model),
// for a clean look at the model: the model's own button, or H, brings it back.
export default function App() {
  const [tab, setTab] = useState<Tab>(fromHash);
  const [sheetsOpened, setSheetsOpened] = useState(tab === 'sheets');
  const frame = useRef<HTMLIFrameElement>(null);
  const layout = useLayout();
  const [max, setMax] = useState(layout.device === 'fold');
  const [bare, setBare] = useState(false);
  const [foldMode, setFoldMode] = useState<FoldMode>(() => (localStorage.getItem(FOLD_KEY) === 'split' ? 'split' : 'full'));
  const wasFold = useRef(layout.device === 'fold');

  useEffect(() => {
    const on = () => setTab(fromHash());
    addEventListener('hashchange', on);
    return () => removeEventListener('hashchange', on);
  }, []);
  useEffect(() => {
    if (tab !== 'sheets') return;
    setSheetsOpened(true);
    frame.current?.contentWindow?.focus();
  }, [tab]);
  // The foldable's inside screen follows the phone's tilt: each turn gives the model the whole screen
  // again. Folding it shut, back to the outside (phone) screen, hands the header back.
  useEffect(() => {
    if (layout.device === 'fold') setMax(true);
    else if (wasFold.current) setMax(false);
    wasFold.current = layout.device === 'fold';
  }, [layout.device, layout.portrait]);
  const chooseFold = (m: FoldMode) => { setFoldMode(m); localStorage.setItem(FOLD_KEY, m); };

  const link = (t: Tab, label: string, title: string, icon: React.ReactNode) =>
    <a href={`#${t}`} title={title} className={tab === t ? 'active' : undefined} aria-current={tab === t ? 'page' : undefined}>
      {icon}<span>{label}</span>
    </a>;
  const tabs = (cls: string) => <nav className={cls} aria-label="Sections">
    {link('model', 'Model', '3D model',
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><path d="M12 3 21 8v8l-9 5-9-5V8z"/><path d="m3 8 9 5 9-5M12 13v8"/></svg>)}
    {link('renderings', 'Renderings', 'Twilight architectural renderings',
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.5"/><path d="m21 16-5-5-6 6-3-3-4 4"/></svg>)}
    {link('sheets', 'Sheets', 'Drawing sheets',
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M9 9v11"/></svg>)}
  </nav>;
  const maxed = max && tab === 'model';
  const clean = bare && tab === 'model';
  const split = layout.device === 'fold' && layout.portrait && foldMode === 'split';

  return <div className={maxed || clean ? 'app max' : 'app'} data-device={layout.device}>
    <header className="site-header" hidden={maxed || clean}>
      <div className="brand"><span className="kicker">A-frame garage · Concept</span><strong>Collector's Garage</strong></div>
      {tabs('tabs')}
      <div className="meta"><span>A-frame · glass gable · lounge, library and planting</span><small>5 Porsches · lifts · light baked in Cycles</small></div>
    </header>
    <main className="panes">
      <section className="pane" hidden={tab !== 'model'} aria-label="3D model">
        {maxed && !clean && tabs('tabs tabs-float')}
        <ModelView layout={layout} max={max} onMax={setMax} split={split && !bare} foldMode={foldMode} onFoldMode={chooseFold} bare={bare} onBare={setBare} />
      </section>
      <section className="pane scroll" hidden={tab !== 'renderings'} aria-label="Architectural renderings">
        <RenderingsView active={tab === 'renderings'} />
      </section>
      <section className="pane" hidden={tab !== 'sheets'} aria-label="Drawing sheets">
        {sheetsOpened && <iframe ref={frame} className="sheets" src="./drawings/index.html" title="Drawing sheets: A-101 floor plan and A-201 exterior elevations"
          onLoad={e => { if (fromHash() === 'sheets') e.currentTarget.contentWindow?.focus(); }} />}
      </section>
    </main>
  </div>;
}
