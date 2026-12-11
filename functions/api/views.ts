// The views menu's shared list: the views saved and named on the site, and the built-in views taken
// out of the menu. Anyone may read it (GET). Changing it (POST) takes the edit passcode, the
// EDIT_PASSCODE secret set on the Pages project. The list is one JSON value in Workers KV (binding
// VIEWS); the live site and the pull request previews each have their own namespace (wrangler.toml).

interface KV { get(key: string, type: 'json'): Promise<unknown>; put(key: string, value: string): Promise<void> }
type Env = {VIEWS: KV; EDIT_PASSCODE?: string};
type Ctx = {request: Request; env: Env};
type Saved = {id: string; name: string; pos: number[]; target: number[]; hfov: number; cut: number};
type State = {saved: Saved[]; hidden: string[]};

const KEY = 'views', NAME_MAX = 40, SAVED_MAX = 200, HIDDEN_MAX = 200;

const json = (data: unknown, status = 200) =>
  new Response(JSON.stringify(data), {status, headers: {'content-type': 'application/json', 'cache-control': 'no-store'}});

async function read(env: Env): Promise<State> {
  const s = await env.VIEWS.get(KEY, 'json') as Partial<State> | null;
  return {saved: Array.isArray(s?.saved) ? s.saved : [], hidden: Array.isArray(s?.hidden) ? s.hidden : []};
}

/** The passcode check, in a time that does not depend on how much of it was right. */
async function same(a: string, b: string) {
  const enc = new TextEncoder();
  const [x, y] = await Promise.all([a, b].map(s => crypto.subtle.digest('SHA-256', enc.encode(s))));
  const u = new Uint8Array(x), v = new Uint8Array(y);
  let d = 0;
  for (let i = 0; i < u.length; i++) d |= u[i] ^ v[i];
  return d === 0;
}

const num = (v: unknown, lo: number, hi: number) => typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi;
const vec = (v: unknown) => Array.isArray(v) && v.length === 3 && v.every(n => num(n, -1e4, 1e4));
const text = (v: unknown, max: number): v is string => typeof v === 'string' && v.trim().length > 0 && v.length <= max;

export const onRequestGet = async ({env}: Ctx) => json(await read(env));

/**
 * One change: {passcode, op} with op one of
 *   check                          (only tests the passcode)
 *   save    view: {name, pos, target, hfov, cut}
 *   delete  id: a saved view's id
 *   hide    name: a built-in view's name
 *   restore                        (brings back every hidden built-in view)
 * Answers with the whole list after the change, and a new view's id.
 */
export async function onRequestPost({request, env}: Ctx) {
  if (!env.EDIT_PASSCODE) return json({error: 'Editing is not set up on the server yet'}, 503);
  let body: Record<string, unknown>;
  try { body = await request.json() as Record<string, unknown>; } catch { return json({error: 'Not JSON'}, 400); }
  if (typeof body.passcode !== 'string' || !(await same(body.passcode, env.EDIT_PASSCODE))) return json({error: 'Wrong passcode'}, 401);
  const s = await read(env);
  let id: string | undefined;
  switch (body.op) {
    case 'check': return json(s);
    case 'save': {
      const v = (body.view ?? {}) as Record<string, unknown>;
      if (!text(v.name, NAME_MAX) || !vec(v.pos) || !vec(v.target) || !num(v.hfov, 1, 179) || !num(v.cut, 1, 32)) return json({error: 'Not a view'}, 400);
      if (s.saved.length >= SAVED_MAX) return json({error: `There are already ${SAVED_MAX} saved views`}, 409);
      id = crypto.randomUUID().replaceAll('-', '').slice(0, 12);
      s.saved.push({id, name: v.name.trim(), pos: v.pos as number[], target: v.target as number[], hfov: v.hfov as number, cut: v.cut as number});
      break;
    }
    case 'delete':
      if (typeof body.id !== 'string') return json({error: 'No view to delete'}, 400);
      s.saved = s.saved.filter(v => v.id !== body.id);
      break;
    case 'hide':
      if (!text(body.name, 80) || body.name === 'Overview') return json({error: 'Not a view that can be deleted'}, 400);
      if (!s.hidden.includes(body.name) && s.hidden.length < HIDDEN_MAX) s.hidden.push(body.name);
      break;
    case 'restore':
      s.hidden = [];
      break;
    default:
      return json({error: 'Unknown change'}, 400);
  }
  await env.VIEWS.put(KEY, JSON.stringify(s));
  return json({...s, id});
}
