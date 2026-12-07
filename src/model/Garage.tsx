import type {GarageRig, GarageState} from './rig.ts';

// The cars and doors: switch a car off and it drives out onto the apron, on and it comes back, with the
// door and the stacker lift working in the right order. Each bay's door, and the lounge door, has its own
// switch; a car on the move opens a shut door and closes it again behind it.
export default function Garage({rig, state}: {rig: GarageRig | null; state: GarageState}) {
  const bays = state.bays.filter(b => state.cars.some(c => c.bay === b.bay));
  const inside = state.cars.filter(c => c.inside).length;
  return <div className="md-pop md-garage" role="dialog" aria-label="Cars and doors">
    <header>
      <b>{inside} of {state.cars.length} cars in</b>
      <p>Switch a car off and it drives out; on, and it comes back. In bay 4 the car under the lift backs out first, so the lift can come down for the one on it. A shut door opens for a car and closes behind it.</p>
      <div className="gp-actions">
        <button type="button" onClick={() => rig?.allCars(true)}>All in</button>
        <button type="button" onClick={() => rig?.allCars(false)}>All out</button>
        <button type="button" onClick={() => rig?.cycle()} title="Every bay: its cars out, then back in">Run a cycle</button>
      </div>
      <div className="gp-actions">
        <button type="button" onClick={() => rig?.allDoors(true)}>Open all doors</button>
        <button type="button" onClick={() => rig?.allDoors(false)}>Close all doors</button>
      </div>
    </header>
    {state.lounge !== null && <section className="gp-bay">
      <div className="gp-bay-head"><b>Lounge</b><span>The glass bay by the sectional</span></div>
      <label className={state.lounge ? 'gp-car gp-door on' : 'gp-car gp-door'}>
        <input type="checkbox" className="sw" checked={state.lounge} onChange={e => rig?.setLounge(e.target.checked)} />
        <span><b>Door</b><small>{state.lounge ? 'Open' : 'Shut'}</small></span>
      </label>
    </section>}
    {bays.map(b => <section key={b.bay} className="gp-bay">
      <div className="gp-bay-head"><b>Bay {b.bay}</b><span className={b.status ? 'busy' : ''}>{b.status ?? (b.liftDown ? 'Lift down' : '')}</span></div>
      {b.door !== null && <label className={b.door ? 'gp-car gp-door on' : 'gp-car gp-door'}>
        <input type="checkbox" className="sw" checked={b.door} onChange={e => rig?.setDoor(b.bay, e.target.checked)} />
        <span><b>Door</b><small>{b.door ? 'Open' : 'Shut'}</small></span>
      </label>}
      {state.cars.filter(c => c.bay === b.bay).sort((x, y) => Number(y.upper) - Number(x.upper)).map(c =>
        <label key={c.id} className={c.want ? 'gp-car on' : 'gp-car'}>
          <input type="checkbox" className="sw" checked={c.want} onChange={e => rig?.setCar(c.id, e.target.checked)} />
          <span><b>{c.name}</b><small>{!c.inside ? 'Out on the apron' : c.upper ? 'On the lift' : state.cars.some(o => o.bay === b.bay && o.upper) ? 'Under the lift' : 'On the floor'}</small></span>
        </label>)}
    </section>)}
  </div>;
}
