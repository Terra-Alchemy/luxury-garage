import ModelView from './model/ModelView.tsx';

// One page: the header from the Mesa Townhomes site and the 3D model under it, full height.
export default function App() {
  return <div className="app">
    <header className="site-header">
      <div className="brand">
        <span className="kicker">Garage study · Concept</span>
        <strong>Collector's Garage</strong>
      </div>
      <span />
      <div className="meta">
        <span>56'-0" × 34'-0" · 15'-0" ceiling</span>
        <small>5 Porsches · 4 four-post lifts · daylit</small>
      </div>
    </header>
    <main className="panes">
      <section className="pane"><ModelView /></section>
    </main>
  </div>;
}
