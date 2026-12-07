import {useEffect, useRef} from 'react';
import type {AframeViewer, Plan} from './viewer.ts';

// "You are here" plan in the corner of the 3D view: the baked model seen from above, cut at hand
// height (drawn by the viewer once the model has loaded), with the camera as a dot and a view cone.

const PW = 260;
const CONE = 52, HALF = 38, EDGE = 7;
const wedge = (() => {
  const a = (HALF * Math.PI) / 180, x = CONE * Math.cos(a), y = CONE * Math.sin(a);
  return `M0 0 L${x.toFixed(1)} ${(-y).toFixed(1)} A${CONE} ${CONE} 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)} Z`;
})();

export default function Minimap({viewer, plan, hidden}: {viewer: AframeViewer | null; plan: Plan; hidden: boolean}) {
  const marker = useRef<SVGGElement>(null);
  const cone = useRef<SVGPathElement>(null);
  const s = PW / (plan.x1 - plan.x0), ph = Math.round((plan.z1 - plan.z0) * s);
  useEffect(() => {
    if (!viewer) return;
    viewer.onView = v => {
      const cx = Math.min(Math.max((v.x - plan.x0) * s, EDGE), PW - EDGE), cy = Math.min(Math.max((v.z - plan.z0) * s, EDGE), ph - EDGE);
      marker.current?.setAttribute('transform', `translate(${cx.toFixed(1)} ${cy.toFixed(1)})`);
      cone.current?.setAttribute('transform', `rotate(${((Math.atan2(v.fz, v.fx) * 180) / Math.PI).toFixed(1)})`);
    };
    viewer.refeed();
    return () => { viewer.onView = null; };
  }, [viewer, plan, s, ph]);
  return <div className="md-map" style={{width: PW, height: ph}} hidden={hidden} aria-hidden>
    <img src={plan.url} width={PW} height={ph} alt="" draggable={false} />
    <svg width={PW} height={ph} viewBox={`0 0 ${PW} ${ph}`}>
      <defs>
        <radialGradient id="md-cone" cx="0" cy="0" r={CONE} gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1d4a3a" stopOpacity="0.6" />
          <stop offset="0.45" stopColor="#1d4a3a" stopOpacity="0.26" />
          <stop offset="1" stopColor="#1d4a3a" stopOpacity="0" />
        </radialGradient>
      </defs>
      <g ref={marker} transform={`translate(${PW / 2} ${ph / 2})`}>
        <path ref={cone} d={wedge} fill="url(#md-cone)" />
        <circle r="5" fill="#234d3e" stroke="#fbfbf5" strokeWidth="2" />
      </g>
    </svg>
    <span className="md-map-level">Plan · north up</span>
  </div>;
}
