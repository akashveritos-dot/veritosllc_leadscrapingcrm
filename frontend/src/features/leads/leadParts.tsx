import {useState} from 'react';
import {HStack} from '@astryxdesign/core/Layout';
import {Selector} from '@astryxdesign/core/Selector';
import {Text} from '@astryxdesign/core/Text';
import {useToast} from '@astryxdesign/core/Toast';
import {Tooltip} from '@astryxdesign/core/Tooltip';
import {errorMessage, request} from '../../lib/api';
import {STATUSES, STATUS_LABEL} from './leadQuery';

export type Person = {id: number; name: string};
export type Facet = {value: string; count: number};
export type Facets = {
  groups: Facet[]; industries: Facet[]; cities: Facet[]; strengths: Facet[]; statuses: Facet[]; lists: Facet[];
  email: Facet[]; website: Facet[]; owner: Facet[]; assignees: (Person & {role: string})[];
};
export type LeadRow = {
  id: number; company: string; industry: string; industry_group: string; city: string; score: number; strength: string;
  list_name: string; status: string; assigned_to: Person | null; contact_name: string | null; contact_title: string | null;
  email_status: 'unverified' | 'none'; website_status: 'checked' | 'none_found'; phone: string | null;
  first_found_at: string | null; first_found_precision: string | null;
};
type Timed = {at: string | null; precision: string | null};
export type LeadState = {status: string; assigned_to: Person | null; updated_at: string | null; updated_by: Person | null};
export type LeadDetail = {
  id: number; list_name: string; score: number; strength: string; score_source: string;
  score_breakdown: {area: string; points: number; max: number; reason: string}[];
  research_notes: string | null; data_notes: string | null; research_status: string | null;
  first_found: Timed; last_researched: Timed; state: LeadState;
  company: {
    id: number; name: string; industry: string; industry_group: string; website: string | null; website_status: string;
    phone: string | null; address: string | null; city: string | null; state: string | null; zip: string | null; maps_url: string | null;
    vehicles: number | null; drivers: number | null; employee_count: number | null;
  };
  contacts: {id: number; name: string; title: string | null; email: string | null; email_status: string | null; is_decision_maker: boolean; role_confirmed: boolean}[];
  discoveries: {keyword: string | null; search_query: string | null; location: string | null; discovered_at: string | null; time_precision: string | null;
    source: {kind: string; url: string | null; ref_id: string | null; label: string | null} | null}[];
  provenance: {entity_type: string; field: string; value: string | null; status: string; collected_at: string | null; time_precision: string | null; source_kind: string | null}[];
  emails: {id: number; to_email: string | null; subject: string; body: string; mode: string | null; status: string; created_at: string | null}[];
  notes: {id: number; body: string; created_at: string; user: Person | null}[];
  activity: {at: string; action: string; user: Person | null; before: Record<string, unknown> | null; after: Record<string, unknown> | null}[];
  can: {edit: boolean; assign: boolean};
};

const dateFmt = new Intl.DateTimeFormat(undefined, {year: 'numeric', month: 'short', day: 'numeric'});
export const formatDate = (iso: string | null) => (iso ? dateFmt.format(new Date(iso)) : 'Not recorded');

export const BATCH_NOTE = 'Batch save time: when this collection batch was saved, not the exact moment this company was found.';

/** A date, marked "batch" with an explanation when it is a batch save time rather than an exact time. */
export function FoundDate({at, precision}: {at: string | null; precision: string | null}) {
  if (!at) return <Text type="supporting">Not recorded</Text>;
  if (precision !== 'batch') return <Text>{formatDate(at)}</Text>;
  return <Tooltip content={BATCH_NOTE}>{`${formatDate(at)} · batch time`}</Tooltip>;
}

export const strengthText = (score: number, strength: string) => `${score} · ${strength}`;

/**
 * Status and assignee controls. Enabled only when the server says the user may change them; the server still decides,
 * and its refusal is shown as an error toast. Calls `onChanged` after a successful change so the caller refetches.
 */
export function LeadStateControls({leadId, state, can, assignees, onChanged}: {
  leadId: number; state: LeadState; can: {edit: boolean; assign: boolean}; assignees: Person[]; onChanged: () => void;
}) {
  const showToast = useToast();
  const [busy, setBusy] = useState<'status' | 'assignee' | null>(null);
  const save = async (field: 'status' | 'assignee', body: Record<string, unknown>, done: string) => {
    setBusy(field);
    try {
      await request(`/api/leads/${leadId}/state`, {method: 'PATCH', body});
      showToast({body: done});
      onChanged();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };
  const people = state.assigned_to && !assignees.some(a => a.id === state.assigned_to!.id) ? [...assignees, state.assigned_to] : assignees;
  return (
    <HStack gap={3} wrap="wrap">
      <Selector
        label="Status" size="sm" value={state.status} isLoading={busy === 'status'}
        isDisabled={!can.edit} disabledMessage="Your role can't change this lead's status."
        options={STATUSES.map(s => ({value: s, label: STATUS_LABEL[s]}))}
        onChange={v => v && v !== state.status && void save('status', {status: v}, `Status set to ${STATUS_LABEL[v]}.`)}
      />
      <Selector
        label="Assigned to" size="sm" hasClear placeholder="Unassigned" isLoading={busy === 'assignee'}
        value={state.assigned_to ? String(state.assigned_to.id) : null}
        isDisabled={!can.assign} disabledMessage="Only administrators and managers can assign leads."
        options={people.map(p => ({value: String(p.id), label: p.name}))}
        onChange={v => {
          const id = v == null ? null : Number(v);
          if (id === (state.assigned_to?.id ?? null)) return;
          void save('assignee', {assigned_to: id}, id == null ? 'Lead unassigned.' : `Assigned to ${people.find(p => p.id === id)?.name}.`);
        }}
      />
    </HStack>
  );
}
