import ModelView from './model/ModelView.tsx';

// One page: the header from the Mesa Townhomes site and the 3D model under it, full height.
export default function App() {
  return <div className="app">
    <header className="site-header">
      <div className="brand">
        <span className="kicker">A-frame garage · Concept</span>
        <strong>Collector's Garage</strong>
      </div>
      <span />
      <div className="meta">
        <span>A-frame · glass gable · lounge, library and planting</span>
        <small>5 Porsches · lifts · light baked in Cycles</small>
      </div>
    </header>
    <main className="panes">
      <section className="pane"><ModelView /></section>
    </main>
  </div>;
}
