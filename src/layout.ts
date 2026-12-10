import {useEffect, useState} from 'react';

// Which screen the site is on, for the parts of the layout CSS alone can't decide.
//   fold:    the large inside screen of a foldable phone opened flat. It is near-square (about
//            760 x 840 CSS px), so it is told apart by shape, not by a device name.
//   phone:   a touch screen whose short side is phone-sized.
//   desktop: everything else (laptops, desktops, tablets).
// Orientation comes from screen.orientation when the screen itself is the near-square one: Safari's
// toolbars take enough height that a portrait page on the inside screen can measure wider than tall.
// Elsewhere the page's own shape decides.
//
// Neither the Viewport Segments media features ((horizontal-viewport-segments: 2)) nor the Device
// Posture API help here: Safari supports neither, and both describe a fold that splits the screen in
// two (a hinge, or a half-folded book posture), not one flat, seamless screen.
//
// ?device=fold|phone|desktop forces a layout, for trying them in a desktop browser.

export type Device = 'desktop' | 'phone' | 'fold';
export type Layout = {device: Device; portrait: boolean; touch: boolean};

const nearSquare = (a: number, b: number) => {
  const s = Math.min(a, b), l = Math.max(a, b);
  return s >= 560 && l <= 1000 && l / s <= 1.3;
};

function read(): Layout {
  const w = innerWidth, h = innerHeight;
  const touch = matchMedia('(pointer: coarse)').matches;
  const force = new URLSearchParams(location.search).get('device');
  const squareScreen = nearSquare(screen.width, screen.height);
  const fold = force === 'fold' || (!force && touch && (squareScreen || nearSquare(w, h)));
  const so = screen.orientation?.type;
  const portrait = fold && squareScreen && so ? so.startsWith('portrait') : h >= w;
  const device: Device = fold ? 'fold' : force === 'phone' || (!force && touch && Math.min(w, h) < 560) ? 'phone' : 'desktop';
  return {device, portrait, touch: touch || force === 'fold' || force === 'phone'};
}

const same = (a: Layout, b: Layout) => a.device === b.device && a.portrait === b.portrait && a.touch === b.touch;

/** The current layout, updated as the window resizes or the phone turns. */
export function useLayout(): Layout {
  const [layout, setLayout] = useState(read);
  useEffect(() => {
    const on = () => setLayout(l => { const n = read(); return same(l, n) ? l : n; });
    const coarse = matchMedia('(pointer: coarse)');
    addEventListener('resize', on);
    screen.orientation?.addEventListener('change', on);
    coarse.addEventListener('change', on);
    return () => {
      removeEventListener('resize', on);
      screen.orientation?.removeEventListener('change', on);
      coarse.removeEventListener('change', on);
    };
  }, []);
  return layout;
}
