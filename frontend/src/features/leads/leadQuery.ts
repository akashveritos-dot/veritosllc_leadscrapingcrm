/** Pure helpers for the lead directory: URL query <-> filters, chips, and text parsing. The URL query uses the API's own parameter names. */

export const STATUSES = ['new', 'contacted', 'follow_up', 'qualified', 'not_interested', 'not_a_fit'] as const;
export const STATUS_LABEL: Record<string, string> = {
  new: 'New', contacted: 'Contacted', follow_up: 'Follow up', qualified: 'Qualified', not_interested: 'Not interested', not_a_fit: 'Not a fit',
};
export const SORTS = ['score', 'company', 'city', 'industry', 'first_found', 'status'] as const;
export type SortKey = (typeof SORTS)[number];
export const PAGE_SIZES = [25, 50, 100];

/** Filters that may repeat in the query string. */
export const MULTI = ['group', 'industry', 'city', 'strength', 'status'] as const;
/** Filters with one value. */
export const SINGLE = ['list', 'assigned', 'email', 'website', 'owner', 'min_score', 'max_score'] as const;
export type FilterKey = (typeof MULTI)[number] | (typeof SINGLE)[number];

export const FILTER_LABEL: Record<FilterKey, string> = {
  group: 'Industry group', industry: 'Industry', city: 'City', strength: 'Strength', status: 'Status', list: 'List',
  assigned: 'Assigned', email: 'Email', website: 'Website', owner: 'Owner', min_score: 'Score from', max_score: 'Score to',
};

export const VALUE_LABEL: Partial<Record<FilterKey, Record<string, string>>> = {
  status: STATUS_LABEL,
  list: {top600: 'Top 600', overflow: 'Overflow'},
  assigned: {me: 'Assigned to me', none: 'Unassigned'},
  email: {has: 'Has email (not verified)', none: 'No email'},
  website: {checked: 'Website checked', none_found: 'No website found'},
  owner: {named: 'Person named', none: 'No person named'},
};

const ALLOWED = new Set<string>(['q', ...MULTI, ...SINGLE, 'sort', 'dir', 'page', 'page_size']);

export type ListView = {q: string; sort: SortKey; dir: 'asc' | 'desc'; page: number; pageSize: number};

export function readView(sp: URLSearchParams): ListView {
  const sort = SORTS.includes(sp.get('sort') as SortKey) ? (sp.get('sort') as SortKey) : 'score';
  const dir = sp.get('dir') === 'asc' ? 'asc' : 'desc';
  const page = Math.max(1, Math.floor(Number(sp.get('page')) || 1));
  const size = Number(sp.get('page_size'));
  return {q: sp.get('q') ?? '', sort, dir, page, pageSize: PAGE_SIZES.includes(size) ? size : 25};
}

/** The query sent to GET /api/leads: only known parameters, empty values dropped. */
export function apiQuery(sp: URLSearchParams): string {
  const out = new URLSearchParams();
  sp.forEach((v, k) => { if (ALLOWED.has(k) && v.trim() !== '') out.append(k, v.trim()); });
  return out.toString();
}

/** Returns a copy with `key` set to `values` (removed when empty). Any filter change goes back to page 1. */
export function setParam(sp: URLSearchParams, key: string, values: string | string[] | null): URLSearchParams {
  const next = new URLSearchParams(sp);
  next.delete(key);
  for (const v of values == null ? [] : Array.isArray(values) ? values : [values]) if (v !== '') next.append(key, v);
  if (key !== 'page') next.delete('page');
  return next;
}

export function removeValue(sp: URLSearchParams, key: string, value: string): URLSearchParams {
  return setParam(sp, key, sp.getAll(key).filter(v => v !== value));
}

/** Keeps sort, direction and page size; drops search and every filter. */
export function clearFilters(sp: URLSearchParams): URLSearchParams {
  const next = new URLSearchParams();
  for (const k of ['sort', 'dir', 'page_size']) { const v = sp.get(k); if (v) next.set(k, v); }
  return next;
}

export type Chip = {key: string; value: string; label: string};

/** One removable chip per active filter value. `names` maps assignee ids to names. */
export function chips(sp: URLSearchParams, names: Record<string, string> = {}): Chip[] {
  const out: Chip[] = [];
  const q = sp.get('q')?.trim();
  if (q) out.push({key: 'q', value: q, label: `Search: ${q}`});
  for (const key of [...MULTI, ...SINGLE]) {
    for (const value of sp.getAll(key)) {
      if (!value) continue;
      const label = key === 'assigned'
        ? VALUE_LABEL.assigned![value] ?? `Assigned to ${names[value] ?? `user #${value}`}`
        : `${FILTER_LABEL[key]}: ${VALUE_LABEL[key]?.[value] ?? value}`;
      out.push({key, value, label});
    }
  }
  return out;
}

export type ResearchLine = {label: string; text: string};
const RESEARCH_LABELS = ['About', 'May need', 'How it helps', 'Ask on the call'];

/** Splits research_notes into its labelled lines; unlabelled text is kept under "Notes". */
export function parseResearch(notes: string | null | undefined): ResearchLine[] {
  const out: ResearchLine[] = [];
  for (const raw of (notes ?? '').split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const label = RESEARCH_LABELS.find(l => line.toLowerCase().startsWith(`${l.toLowerCase()}:`));
    if (label) out.push({label, text: line.slice(label.length + 1).trim()});
    else if (out.length && out[out.length - 1].label === 'Notes') out[out.length - 1].text += `\n${line}`;
    else out.push({label: 'Notes', text: line});
  }
  return out;
}

type Activity = {action: string; before: Record<string, unknown> | null; after: Record<string, unknown> | null};

const who = (v: unknown) => (v && typeof v === 'object' && 'name' in v ? String((v as {name: unknown}).name) : v == null ? 'nobody' : `user #${String(v)}`);

/** One readable sentence for a lead activity row. */
export function describeActivity(a: Activity): string {
  if (a.action === 'lead.status_changed') {
    const from = STATUS_LABEL[String(a.before?.status)] ?? String(a.before?.status ?? 'none');
    const to = STATUS_LABEL[String(a.after?.status)] ?? String(a.after?.status ?? 'none');
    return `Status changed from ${from} to ${to}`;
  }
  if (a.action === 'lead.assigned') {
    const to = a.after?.assigned_to;
    return to == null ? `Unassigned (was ${who(a.before?.assigned_to)})` : `Assigned to ${who(to)}`;
  }
  if (a.action === 'lead.note_added') return 'Note added';
  return a.action;
}
