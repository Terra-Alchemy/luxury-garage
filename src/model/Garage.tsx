import type {GarageRig, GarageState} from './rig.ts';

// The cars and doors: switch a car off and it drives out onto the apron, on and it comes back, with the
// door and the stacker lift working in the right order; the lounge door opens on its own switch.
export default function Garage({rig, state}: {rig: GarageRig | null; state: GarageState}) {
  const bays = state.bays.filter(b => state.cars.some(c => c.bay === b.bay));
  const inside = state.cars.filter(c => c.inside).length;
  return <div className="md-pop md-garage" role="dialog" aria-label="Cars and doors">
    <header>
      <b>{inside} of {state.cars.length} cars in</b>
      <p>Switch a car off and it drives out; on, and it comes back. In bay 4 the car under the lift backs out first, so the lift can come down for the one on it.</p>
      <div className="gp-actions">
        <button type="button" onClick={() => rig?.allCars(true)}>All in</button>
        <button type="button" onClick={() => rig?.allCars(false)}>All out</button>
        <button type="button" onClick={() => rig?.cycle()} title="Every bay: its cars out, then back in">Run a cycle</button>
      </div>
    </header>
    {bays.map(b => <section key={b.bay} className="gp-bay">
      <div className="gp-bay-head"><b>Bay {b.bay}</b><span className={b.status ? 'busy' : ''}>{b.status ?? (b.liftDown ? 'Lift down' : '')}</span></div>
      {state.cars.filter(c => c.bay === b.bay).sort((x, y) => Number(y.upper) - Number(x.upper)).map(c =>
        <label key={c.id} className={c.want ? 'gp-car on' : 'gp-car'}>
          <input type="checkbox" className="sw" checked={c.want} onChange={e => rig?.setCar(c.id, e.target.checked)} />
          <span><b>{c.name}</b><small>{!c.inside ? 'Out on the apron' : c.upper ? 'On the lift' : state.cars.some(o => o.bay === b.bay && o.upper) ? 'Under the lift' : 'On the floor'}</small></span>
        </label>)}
    </section>)}
    {state.lounge !== null && <section className="gp-bay">
      <label className={state.lounge ? 'gp-car on' : 'gp-car'}>
        <input type="checkbox" className="sw" checked={state.lounge} onChange={e => rig?.setLounge(e.target.checked)} />
        <span><b>Lounge door</b><small>The glass door by the sectional</small></span>
      </label>
    </section>}
  </div>;
}
