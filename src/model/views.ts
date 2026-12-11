import type {Pose} from './viewer.ts';

// The views menu's shared list, kept on the server (functions/api/views.ts): the views saved and
// named on the site, and the built-in views taken out of the menu. Everyone sees the same list;
// changing it takes the edit passcode, which this browser remembers once it has been accepted.
// A built-in view that was deleted is only hidden, and can be brought back.

/** A saved camera: where it stands and looks, and the level cut that was on (feet; 32 is off). */
export type SavedView = Pose & {id: string; name: string; cut: number};
export type Shared = {saved: SavedView[]; hidden: string[]};
export type Edit =
  | {op: 'check'}
  | {op: 'save'; view: Omit<SavedView, 'id'>}
  | {op: 'delete'; id: string}
  | {op: 'hide'; name: string}
  | {op: 'restore'};

const API = './api/views';
const PASS = 'garage.passcode';
export const NAME_MAX = 40;

export class EditError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

export async function fetchShared(): Promise<Shared> {
  const r = await fetch(API, {cache: 'no-store'});
  if (!r.ok) throw new EditError(r.status, r.statusText);
  const s = await r.json() as Partial<Shared>;
  return {saved: Array.isArray(s.saved) ? s.saved : [], hidden: Array.isArray(s.hidden) ? s.hidden : []};
}

/** Make a change; the server answers with the whole list after it (and a new view's id). */
export async function editShared(e: Edit, passcode: string): Promise<Shared & {id?: string}> {
  const r = await fetch(API, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({...e, passcode})});
  const body = await r.json().catch(() => ({})) as Partial<Shared> & {id?: string; error?: string};
  if (!r.ok) throw new EditError(r.status, body.error ?? r.statusText);
  return {saved: body.saved ?? [], hidden: body.hidden ?? [], id: body.id};
}

const store = {
  get: () => { try { return localStorage.getItem(PASS); } catch { return null; } },
  set: (p: string | null) => { try { if (p === null) localStorage.removeItem(PASS); else localStorage.setItem(PASS, p); } catch { /* storage off: asked again next visit */ } },
};
export const loadPass = store.get;
export const storePass = store.set;

/** "View 1", or the first number not taken. */
export function nextName(taken: string[]) {
  for (let i = 1; ; i++) if (!taken.includes(`View ${i}`)) return `View ${i}`;
}
