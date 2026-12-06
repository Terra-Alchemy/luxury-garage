import {useEffect, useRef, type RefObject} from 'react';
import type {PlanItem} from './garage.ts';
import {BAYS, CAR_Z, D, LIFT, LOUNGE_X, W, WALL, X_E, X_W} from './layout.ts';

// "You are here" plan in the corner of the 3D view, as on the Mesa Townhomes site: here the plan
// is drawn from the model itself (walls, casework, stair, lift posts and runways, the cars parked),
// and the lounge in the fifth bay, with the camera dot and a view cone. Doors at the bottom.

export type MapView = {x: number; z: number; fx: number; fz: number};
export type MapFeed = (v: MapView) => void;

const PAD = 1.2;
const X0 = X_W - WALL - PAD, X1 = X_E + WALL + PAD, Z0 = -D - WALL - PAD, Z1 = WALL + PAD + 1.5;
const PW = 280, S = PW / (X1 - X0), PH = Math.round((Z1 - Z0) * S);
const CONE = 52, HALF = 38, EDGE = 7;
const wedge = (() => {
  const a = (HALF * Math.PI) / 180, x = CONE * Math.cos(a), y = CONE * Math.sin(a);
  return `M0 0 L${x.toFixed(1)} ${(-y).toFixed(1)} A${CONE} ${CONE} 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)} Z`;
})();
const px = (x: number) => (x - X0) * S, pz = (z: number) => (z - Z0) * S;

export type MapCar = {id: string; bay: number; upper: boolean; L: number; W: number; inside: boolean};

export default function Minimap({feed, plan, cars, visible}: {feed: RefObject<MapFeed | null>; plan: PlanItem[]; cars: MapCar[]; visible: boolean}) {
  const marker = useRef<SVGGElement>(null);
  const cone = useRef<SVGPathElement>(null);
  useEffect(() => {
    feed.current = v => {
      const cx = Math.min(Math.max(px(v.x), EDGE), PW - EDGE), cy = Math.min(Math.max(pz(v.z), EDGE), PH - EDGE);
      marker.current?.setAttribute('transform', `translate(${cx.toFixed(1)} ${cy.toFixed(1)})`);
      cone.current?.setAttribute('transform', `rotate(${((Math.atan2(v.fz, v.fx) * 180) / Math.PI).toFixed(1)})`);
    };
    return () => { feed.current = null; };
  }, [feed]);
  const rect = (p: PlanItem, i: number) => <rect key={i} className={`mm-${p.kind}`} x={px(p.x0)} y={pz(p.z0)} width={Math.max(0.6, (p.x1 - p.x0) * S)} height={Math.max(0.6, (p.z1 - p.z0) * S)} />;
  return <div className="md-map" style={{width: PW, height: PH}} hidden={!visible} aria-hidden>
    <svg width={PW} height={PH} viewBox={`0 0 ${PW} ${PH}`}>
      <defs>
        <radialGradient id="md-cone" cx="0" cy="0" r={CONE} gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#5e8a63" stopOpacity="0.55" />
          <stop offset="0.45" stopColor="#5e8a63" stopOpacity="0.22" />
          <stop offset="1" stopColor="#5e8a63" stopOpacity="0" />
        </radialGradient>
      </defs>
      <rect className="mm-floor" x={px(X_W)} y={pz(-D)} width={W * S} height={D * S} />
      <text className="mm-bay" x={px(LOUNGE_X)} y={pz(0) + 11}>Lounge</text>
      {BAYS.map((x, i) => <g key={i}>
        {[-1, 1].map(s => <rect key={s} className="mm-run" x={px(x + s * LIFT.runC - LIFT.runW / 2)} y={pz(LIFT.runZ1)} width={LIFT.runW * S} height={(LIFT.runZ0 - LIFT.runZ1) * S} />)}
        <text className="mm-bay" x={px(x)} y={pz(0) + 11}>{i + 1}</text>
      </g>)}
      {cars.filter(c => c.inside).map(c => {
        const x = BAYS[c.bay - 1], w = c.W * S * 0.92, l = c.L * S;
        return <rect key={c.id} className={c.upper ? 'mm-car up' : 'mm-car'} x={px(x) - w / 2 + (c.upper ? 0 : 0)} y={pz(CAR_Z) - l / 2} width={w} height={l} rx={w * 0.28} />;
      })}
      {plan.map(rect)}
      <g ref={marker} transform={`translate(${PW / 2} ${PH / 2})`}>
        <path ref={cone} d={wedge} fill="url(#md-cone)" />
        <circle r="5" fill="#234d3e" stroke="#fbfbf5" strokeWidth="2" />
      </g>
    </svg>
    <span className="md-map-level">Plan · doors below</span>
  </div>;
}
