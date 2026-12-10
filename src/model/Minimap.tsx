import {useEffect, useMemo, useRef, useState} from 'react';
import type {AframeViewer, Plan} from './viewer.ts';

// "You are here" plan in the corner of the 3D view: the baked model seen from above, cut at hand
// height (drawn by the viewer once the model has loaded), with the camera as a dot and a view cone.
// On a foldable's inside screen held upright it can fill the lower half instead (MapPanel).

const CONE = 52, HALF = 38, EDGE = 7;
const wedge = (r: number) => {
  const a = (HALF * Math.PI) / 180, x = r * Math.cos(a), y = r * Math.sin(a);
  return `M0 0 L${x.toFixed(1)} ${(-y).toFixed(1)} A${r} ${r} 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)} Z`;
};

/** The plan at a given width in CSS pixels (260 in the corner of a desktop view). */
export default function Minimap({viewer, plan, hidden, width = 260, panel = false}: {viewer: AframeViewer | null; plan: Plan; hidden: boolean; width?: number; panel?: boolean}) {
  const marker = useRef<SVGGElement>(null);
  const cone = useRef<SVGPathElement>(null);
  const PW = width;
  const s = PW / (plan.x1 - plan.x0), ph = Math.round((plan.z1 - plan.z0) * s);
  // the view cone grows and shrinks a little with the map, within reason
  const r = Math.round(CONE * Math.min(Math.max(PW / 260, 0.7), 1.5));
  const d = useMemo(() => wedge(r), [r]);
  useEffect(() => {
    if (!viewer) return;
    viewer.onView = v => {
      const cx = Math.min(Math.max((v.x - plan.x0) * s, EDGE), PW - EDGE), cy = Math.min(Math.max((v.z - plan.z0) * s, EDGE), ph - EDGE);
      marker.current?.setAttribute('transform', `translate(${cx.toFixed(1)} ${cy.toFixed(1)})`);
      cone.current?.setAttribute('transform', `rotate(${((Math.atan2(v.fz, v.fx) * 180) / Math.PI).toFixed(1)})`);
    };
    viewer.refeed();
    return () => { viewer.onView = null; };
  }, [viewer, plan, s, ph, PW]);
  return <div className={panel ? 'md-map panel' : 'md-map'} style={{width: PW, height: ph}} hidden={hidden} aria-hidden>
    <img src={plan.url} width={PW} height={ph} alt="" draggable={false} />
    <svg width={PW} height={ph} viewBox={`0 0 ${PW} ${ph}`}>
      <defs>
        <radialGradient id="md-cone" cx="0" cy="0" r={r} gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1d4a3a" stopOpacity="0.6" />
          <stop offset="0.45" stopColor="#1d4a3a" stopOpacity="0.26" />
          <stop offset="1" stopColor="#1d4a3a" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g ref={marker} transform={`translate(${PW / 2} ${ph / 2})`}>
        <path ref={cone} d={d} fill="url(#md-cone)" />
        <circle r="5" fill="#234d3e" stroke="#fbfbf5" strokeWidth="2" />
      </g>
    </svg>
    {!panel && <span className="md-map-level">Plan · north up</span>}
  </div>;
}

/** The plan as large as fits the lower half of the screen (the foldable's split layout). */
export function MapPanel({viewer, plan}: {viewer: AframeViewer | null; plan: Plan}) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = box.current!, aspect = (plan.x1 - plan.x0) / (plan.z1 - plan.z0);
    const ro = new ResizeObserver(() => setW(Math.max(0, Math.floor(Math.min(el.clientWidth, el.clientHeight * aspect)))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [plan]);
  return <div className="md-mappanel" aria-label="Floor plan, with where you are">
    <span className="md-mappanel-label">Plan · north up</span>
    <div className="md-mappanel-fit" ref={box}>{w > 0 && <Minimap viewer={viewer} plan={plan} hidden={false} width={w} panel />}</div>
  </div>;
}
