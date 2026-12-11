import type {Pose} from './viewer.ts';

// The visitor's own changes to the views menu, kept in this browser (localStorage): views they
// saved and named, and the built-in ones they deleted. The site has no server, so neither follows
// them to another browser or device. A deleted built-in view is only hidden, and can be put back.

/** A saved camera: where it stands and looks, and the level cut that was on (feet; 32 is off). */
export type SavedView = Pose & {id: string; name: string; cut: number};

const SAVED = 'garage.views', HIDDEN = 'garage.views.hidden';
export const NAME_MAX = 40;

const read = (key: string): unknown => { try { return JSON.parse(localStorage.getItem(key) ?? 'null'); } catch { return null; } };
const write = (key: string, v: unknown) => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* storage off or full: the change lasts until the page closes */ } };
const vec = (v: unknown): v is number[] => Array.isArray(v) && v.length === 3 && v.every(n => typeof n === 'number' && Number.isFinite(n));

export function loadSaved(): SavedView[] {
  const got = read(SAVED);
  if (!Array.isArray(got)) return [];
  return (got as Partial<SavedView>[]).filter(v => !!v && typeof v.id === 'string' && typeof v.name === 'string' && vec(v.pos) && vec(v.target)
    && Number.isFinite(v.hfov) && Number.isFinite(v.cut)) as SavedView[];
}
export const storeSaved = (views: SavedView[]) => write(SAVED, views);

export function loadHidden(): string[] {
  const got = read(HIDDEN);
  return Array.isArray(got) ? got.filter(n => typeof n === 'string') : [];
}
export const storeHidden = (names: string[]) => write(HIDDEN, names);

export const newId = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
/** "View 1", or the first number not taken. */
export function nextName(taken: string[]) {
  for (let i = 1; ; i++) if (!taken.includes(`View ${i}`)) return `View ${i}`;
}
