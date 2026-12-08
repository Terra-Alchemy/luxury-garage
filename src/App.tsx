import {useEffect, useRef, useState} from 'react';
import ModelView from './model/ModelView.tsx';

type Tab = 'model' | 'sheets';
// #presentation was the tab's first name: old links still open the sheets.
const fromHash = (): Tab => (location.hash === '#sheets' || location.hash === '#presentation' ? 'sheets' : 'model');

// Two tabs: the 3D model, and the drawing sheets (floor plan A-101 and elevations A-201, built by
// drawings/floor_plan.py into public/drawings/). The model stays mounted while the sheets are open
// so its loaded scene and camera survive; the sheets load the first time they are opened, and take
// the keyboard whenever they show, so the arrow keys page between sheets straight away.
export default function App() {
  const [tab, setTab] = useState<Tab>(fromHash);
  const [sheetsOpened, setSheetsOpened] = useState(tab === 'sheets');
  const frame = useRef<HTMLIFrameElement>(null);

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

  const link = (t: Tab, label: string, title: string, icon: React.ReactNode) =>
    <a href={`#${t}`} title={title} className={tab === t ? 'active' : undefined} aria-current={tab === t ? 'page' : undefined}>
      {icon}<span>{label}</span>
    </a>;

  return <div className="app">
    <header className="site-header">
      <div className="brand"><span className="kicker">A-frame garage · Concept</span><strong>Collector's Garage</strong></div>
      <nav className="tabs" aria-label="Sections">
        {link('model', 'Model', '3D model',
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><path d="M12 3 21 8v8l-9 5-9-5V8z"/><path d="m3 8 9 5 9-5M12 13v8"/></svg>)}
        {link('sheets', 'Sheets', 'Drawing sheets',
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M9 9v11"/></svg>)}
      </nav>
      <div className="meta"><span>A-frame · glass gable · lounge, library and planting</span><small>5 Porsches · lifts · light baked in Cycles</small></div>
    </header>
    <main className="panes">
      <section className="pane" hidden={tab !== 'model'} aria-label="3D model"><ModelView /></section>
      <section className="pane" hidden={tab !== 'sheets'} aria-label="Drawing sheets">
        {sheetsOpened && <iframe ref={frame} className="sheets" src="./drawings/index.html" title="Drawing sheets: A-101 floor plan and A-201 exterior elevations"
          onLoad={e => { if (fromHash() === 'sheets') e.currentTarget.contentWindow?.focus(); }} />}
      </section>
    </main>
  </div>;
}
