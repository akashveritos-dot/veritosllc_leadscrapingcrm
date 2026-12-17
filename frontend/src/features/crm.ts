/** Pure helpers and shared types for stages 4–10 (tasks, drafts, dashboard). Tested in crm.test.ts. */

export type Ref = {id: number; name: string};
export type LeadRef = {id: number; company: string};

export type TaskKind = 'follow_up' | 'call' | 'meeting' | 'todo';
export type Task = {
  id: number; lead: LeadRef; title: string; kind: TaskKind; due_at: string; done_at: string | null;
  assigned_to: Ref | null; created_by: Ref | null;
};
export const TASK_KIND_LABEL: Record<TaskKind, string> = {follow_up: 'Follow-up', call: 'Call', meeting: 'Meeting', todo: 'To-do'};

export type DraftStatus = 'draft' | 'approved' | 'sent_manually';
export type Draft = {
  id: number; lead: LeadRef; to_email: string | null; subject: string; body: string; mode: string; status: DraftStatus;
  generated_by: 'ai' | 'template'; facts: string[]; created_at: string; updated_at: string | null; approved_by: Ref | null;
};

type Variant = 'success' | 'info' | 'warning' | 'error' | 'neutral';

export const DRAFT_STATUS: Record<DraftStatus, {label: string; variant: Variant}> = {
  draft: {label: 'Draft — not sent', variant: 'warning'},
  approved: {label: 'Approved — not sent yet', variant: 'info'},
  sent_manually: {label: 'Sent by a person', variant: 'success'},
};

export const STRENGTH_VARIANT: Record<string, Variant> = {
  'Very Strong': 'success', Strong: 'info', Moderate: 'neutral', Weak: 'warning', 'Very Weak': 'neutral',
};

export const LEAD_STATUS_VARIANT: Record<string, Variant> = {
  new: 'neutral', contacted: 'info', follow_up: 'warning', qualified: 'success', not_interested: 'neutral', not_a_fit: 'neutral',
};

export type DueState = 'done' | 'overdue' | 'today' | 'upcoming';
export const DUE: Record<DueState, {label: string; variant: Variant}> = {
  done: {label: 'Done', variant: 'success'},
  overdue: {label: 'Overdue', variant: 'error'},
  today: {label: 'Due today', variant: 'warning'},
  upcoming: {label: 'Upcoming', variant: 'neutral'},
};

/** Where a task stands, judged in the viewer's local calendar day. */
export function dueState(t: Pick<Task, 'due_at' | 'done_at'>, now = new Date()): DueState {
  if (t.done_at) return 'done';
  const due = new Date(t.due_at);
  if (due.getTime() < now.getTime()) return 'overdue';
  return due.toDateString() === now.toDateString() ? 'today' : 'upcoming';
}

/** A mailto: link for a person to send the draft from their own mail app. */
export function mailtoHref(to: string | null, subject: string, body: string): string {
  const q = new URLSearchParams({subject, body}).toString().replace(/\+/g, '%20');
  return `mailto:${encodeURIComponent(to ?? '').replace(/%40/g, '@')}?${q}`;
}

export const hasPlaceholder = (text: string) => text.includes('[Your Name]');

export const weightsTotal = (w: Record<string, number>) => Object.values(w).reduce((a, b) => a + (Number.isFinite(b) ? b : 0), 0);

/** Link to the lead directory filtered by one field, e.g. leadsLink('strength', 'Strong'). */
export const leadsLink = (key: string, value: string) => `/leads?${new URLSearchParams({[key]: value}).toString()}`;

export type ActivityDay = {date: string; status_changes: number; notes: number; communications: number; tasks_done: number};
export const ACTIVITY_SERIES: {key: Exclude<keyof ActivityDay, 'date'>; label: string}[] = [
  {key: 'status_changes', label: 'Status changes'},
  {key: 'notes', label: 'Notes'},
  {key: 'communications', label: 'Communications'},
  {key: 'tasks_done', label: 'Tasks done'},
];

/** Totals per series over the period, for the chart's text summary. */
export const activityTotals = (days: ActivityDay[]) =>
  Object.fromEntries(ACTIVITY_SERIES.map(s => [s.key, days.reduce((a, d) => a + (d[s.key] ?? 0), 0)])) as Record<(typeof ACTIVITY_SERIES)[number]['key'], number>;

/** Short readable day label for a YYYY-MM-DD date without shifting it across time zones. */
export const dayLabel = (date: string) => {
  const [y, m, d] = date.split('-').map(Number);
  return new Intl.DateTimeFormat(undefined, {month: 'short', day: 'numeric'}).format(new Date(y, m - 1, d));
};

/** Local "YYYY-MM-DDTHH:MM" to a UTC ISO string for the API. */
export const localToIso = (local: string) => new Date(local).toISOString();

/** Default due time for a new task: tomorrow 09:00 local, as the DateTimeInput value format. */
export function defaultDue(now = new Date()): string {
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 9, 0);
  const p = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T09:00`;
}

const ACTIONS: Record<string, string> = {
  'lead.status_changed': 'Changed status', 'lead.assigned': 'Changed assignment', 'lead.note_added': 'Added a note',
  'lead.scored': 'Scored', 'lead.researched': 'Researched the website', 'task.created': 'Created a task', 'task.updated': 'Updated a task',
  'communication.added': 'Logged a communication', 'draft.created': 'Created an email draft', 'draft.updated': 'Edited an email draft',
  'draft.approved': 'Approved an email draft', 'draft.marked_sent': 'Recorded an email as sent', 'prospect.updated': 'Reviewed a prospect',
  'agent.run': 'Asked the AI command center', 'agent.applied': 'Applied an AI proposal',
};

/** Readable words for an audit action code; unknown codes become "Lead status changed" style text. */
export function actionLabel(action: string): string {
  if (ACTIONS[action]) return ACTIONS[action];
  const words = action.replace(/[._]/g, ' ').trim();
  return words.charAt(0).toUpperCase() + words.slice(1);
}
