export async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path} returned ${r.status}`);
  return r.json() as Promise<T>;
}

/** Formats an ISO UTC time in the viewer's time zone and names the zone. */
export function formatTime(iso: string | null): string {
  if (!iso) return 'Not recorded';
  return new Intl.DateTimeFormat(undefined, {year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short'}).format(new Date(iso));
}

export const num = (n: number | undefined) => (n ?? 0).toLocaleString();
