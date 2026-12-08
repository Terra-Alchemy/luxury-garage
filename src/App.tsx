import {useEffect, useState} from 'react';
import ModelView from './model/ModelView.tsx';

type Tab = 'model' | 'presentation';
const fromHash = (): Tab => (location.hash === '#presentation' ? 'presentation' : 'model');

// Two tabs: the 3D model, and the presentation sheets (floor plan A-101 and elevations A-201,
// built by drawings/floor_plan.py into public/drawings/). The model stays mounted while the sheets
// are open so its loaded scene and camera survive; the sheets load the first time they are opened.
export default function App() {
  const [tab, setTab] = useState<Tab>(fromHash);
  const [sheetsOpened, setSheetsOpened] = useState(tab === 'presentation');

  useEffect(() => {
    const on = () => setTab(fromHash());
    addEventListener('hashchange', on);
    return () => removeEventListener('hashchange', on);
  }, []);
  useEffect(() => { if (tab === 'presentation') setSheetsOpened(true); }, [tab]);

  return <div className="app">
    <header className="site-header">
      <div className="brand"><span className="kicker">A-frame garage · Concept</span><strong>Collector's Garage</strong></div>
      <nav className="tabs" aria-label="Sections">
        <a href="#model" title="3D model" className={tab === 'model' ? 'active' : undefined} aria-current={tab === 'model' ? 'page' : undefined}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><path d="M12 3 21 8v8l-9 5-9-5V8z"/><path d="m3 8 9 5 9-5M12 13v8"/></svg>
          <span>Model</span>
        </a>
        <a href="#presentation" title="Presentation sheets" className={tab === 'presentation' ? 'active' : undefined} aria-current={tab === 'presentation' ? 'page' : undefined}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M9 9v11"/></svg>
          <span>Presentation</span>
        </a>
      </nav>
      <div className="meta"><span>A-frame · glass gable · lounge, library and planting</span><small>5 Porsches · lifts · light baked in Cycles</small></div>
    </header>
    <main className="panes">
      <section className="pane" hidden={tab !== 'model'} aria-label="3D model"><ModelView /></section>
      <section className="pane" hidden={tab !== 'presentation'} aria-label="Presentation sheets">
        {sheetsOpened && <iframe className="sheets" src="./drawings/index.html" title="Drawings: A-101 floor plan and A-201 exterior elevations" />}
      </section>
    </main>
  </div>;
}
