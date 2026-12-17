import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {useParams, useSearchParams} from 'react-router';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {BreadcrumbItem, Breadcrumbs} from '@astryxdesign/core/Breadcrumbs';
import {Button} from '@astryxdesign/core/Button';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {Section} from '@astryxdesign/core/Section';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Tab, TabList} from '@astryxdesign/core/TabList';
import {Table, pixel, proportional, type TableColumn} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {useToast} from '@astryxdesign/core/Toast';
import {ErrorState} from '../../app/states';
import {errorMessage, formatTime, num, request} from '../../lib/api';
import {BATCH_NOTE, FoundDate, LeadStateControls, strengthText, type Facets, type LeadDetail, type Person} from './leadParts';
import {STATUS_LABEL, describeActivity, parseResearch} from './leadQuery';

const TABS = [
  {value: 'overview', label: 'Overview'},
  {value: 'contacts', label: 'Contacts'},
  {value: 'score', label: 'Score'},
  {value: 'research', label: 'Research'},
  {value: 'discovery', label: 'Discovery'},
  {value: 'emails', label: 'Emails'},
  {value: 'activity', label: 'Notes and activity'},
];

type Provenance = LeadDetail['provenance'][number];
const PROVENANCE: Record<string, {label: string; variant: 'success' | 'info' | 'warning' | 'purple' | 'neutral'}> = {
  verified: {label: 'Verified', variant: 'success'},
  public: {label: 'Public record', variant: 'info'},
  estimated: {label: 'Estimated', variant: 'warning'},
  ai_inferred: {label: 'AI inferred', variant: 'purple'},
  missing: {label: 'Missing', variant: 'neutral'},
};

const External = ({href, children}: {href: string | null; children: string}) =>
  href ? <Link href={href} target="_blank" rel="noopener noreferrer">{children}</Link> : <Text type="supporting">Not available</Text>;
const orNone = (v: string | number | null | undefined, none = 'Not recorded') => (v == null || v === '' ? none : typeof v === 'number' ? num(v) : v);
const timeWithPrecision = (at: string | null, precision: string | null) => (at ? `${formatTime(at)}${precision === 'batch' ? ' (batch save time)' : ''}` : 'Not recorded');

/** Multi-line text as one Text per line, so the original line breaks stay. */
const Lines = ({text}: {text: string}) => (
  <VStack gap={1}>{text.split(/\r?\n/).map((l, i) => <Text key={i}>{l || '\u00a0'}</Text>)}</VStack>
);

function Overview({lead}: {lead: LeadDetail}) {
  const c = lead.company;
  return (
    <VStack gap={6}>
      <MetadataList columns="multi" title="Company">
        <MetadataListItem label="Name">{c.name}</MetadataListItem>
        <MetadataListItem label="Industry">{c.industry}</MetadataListItem>
        <MetadataListItem label="Industry group">{c.industry_group}</MetadataListItem>
        <MetadataListItem label="List">{lead.list_name === 'top600' ? 'Top 600' : 'Overflow'}</MetadataListItem>
        <MetadataListItem label="Research status">{orNone(lead.research_status)}</MetadataListItem>
        <MetadataListItem label="Vehicles">{orNone(c.vehicles)}</MetadataListItem>
        <MetadataListItem label="Drivers">{orNone(c.drivers)}</MetadataListItem>
        <MetadataListItem label="Employees">{orNone(c.employee_count)}</MetadataListItem>
      </MetadataList>
      <MetadataList columns="multi" title="Contact information">
        <MetadataListItem label="Phone">{orNone(c.phone)}</MetadataListItem>
        <MetadataListItem label="Address">{[c.address, c.city, c.state, c.zip].filter(Boolean).join(', ') || 'Not recorded'}</MetadataListItem>
        <MetadataListItem label="Website">
          {c.website ? <External href={c.website}>{c.website}</External> : <Text>{c.website_status === 'none_found' ? 'No website found' : 'Not recorded'}</Text>}
        </MetadataListItem>
        <MetadataListItem label="Map"><External href={c.maps_url}>Open in maps</External></MetadataListItem>
      </MetadataList>
      <MetadataList columns="multi" title="Timeline">
        <MetadataListItem label="First found"><FoundDate at={lead.first_found.at} precision={lead.first_found.precision} /></MetadataListItem>
        <MetadataListItem label="Last researched"><FoundDate at={lead.last_researched.at} precision={lead.last_researched.precision} /></MetadataListItem>
      </MetadataList>
    </VStack>
  );
}

function Contacts({lead}: {lead: LeadDetail}) {
  if (!lead.contacts.length) return <EmptyState title="No contacts recorded" description="No person was named in the sources for this company." isCompact />;
  return (
    <List hasDividers>
      {lead.contacts.map(p => (
        <ListItem
          key={p.id} itemKey={p.id} align="start"
          label={<Text weight="bold">{p.name}{p.title ? `, ${p.title}` : ''}</Text>}
          description={
            <VStack gap={0.5}>
              <Text type="supporting">{p.email ? `${p.email} · ${p.email_status === 'unverified' || !p.email_status ? 'Not verified' : p.email_status}` : 'No email address'}</Text>
              <Text type="supporting">
                {p.is_decision_maker ? 'Decision-maker' : 'Contact'}
                {p.role_confirmed ? ' · role confirmed' : ' · named in public records, role not confirmed'}
              </Text>
            </VStack>
          }
        />
      ))}
    </List>
  );
}

function Score({lead}: {lead: LeadDetail}) {
  return (
    <VStack gap={6}>
      <HStack gap={4} vAlign="center" wrap="wrap">
        <Text type="display-3">{lead.score}</Text>
        <VStack gap={0.5}>
          <Text weight="bold">{lead.strength}</Text>
          <Text type="supporting">{lead.score_source === 'imported_baseline' ? 'Original imported score — not rescored' : lead.score_source}</Text>
        </VStack>
      </HStack>
      {lead.score_breakdown.length ? (
        <List hasDividers header={<Heading level={3}>How the score was built</Heading>}>
          {lead.score_breakdown.map(b => (
            <ListItem key={b.area} itemKey={b.area} align="start" label={<Text weight="bold">{b.area}</Text>}
              description={<Text type="supporting">{b.reason}</Text>} endContent={<Text>{b.points} / {b.max}</Text>} />
          ))}
        </List>
      ) : <Text type="supporting">No score breakdown was recorded for this lead.</Text>}
    </VStack>
  );
}

function Research({lead}: {lead: LeadDetail}) {
  const lines = parseResearch(lead.research_notes);
  const columns: TableColumn<Provenance & {key: string}>[] = [
    {key: 'field', header: 'Field', width: pixel(160), renderCell: p => <Text>{p.entity_type} · {p.field}</Text>},
    {key: 'value', header: 'Value', width: proportional(1, {minWidth: 160}), renderCell: p => <Text maxLines={2}>{orNone(p.value, 'Missing')}</Text>},
    {key: 'status', header: 'Status', width: pixel(136), renderCell: p => { const s = PROVENANCE[p.status]; return <Badge label={s?.label ?? p.status} variant={s?.variant ?? 'neutral'} />; }},
    {key: 'source', header: 'Source', width: pixel(120), renderCell: p => <Text type="supporting">{orNone(p.source_kind)}</Text>},
    {key: 'collected', header: 'Collected', width: pixel(220), renderCell: p => <Text type="supporting">{timeWithPrecision(p.collected_at, p.time_precision)}</Text>},
  ];
  return (
    <VStack gap={6}>
      {lines.length ? (
        <MetadataList title="Research notes">
          {lines.map((l, i) => <MetadataListItem key={i} label={l.label}><Lines text={l.text} /></MetadataListItem>)}
        </MetadataList>
      ) : <Text type="supporting">No research notes were recorded.</Text>}
      {lead.data_notes && (
        <VStack gap={2}><Heading level={3}>Data notes</Heading><Lines text={lead.data_notes} /></VStack>
      )}
      <VStack gap={2}>
        <Heading level={3}>Where each fact came from</Heading>
        <Table data={lead.provenance.map((p, i) => ({...p, key: `${i}`}))} columns={columns} idKey="key" density="compact" dividers="rows"
          emptyState={<EmptyState title="No field sources recorded" isCompact />} />
      </VStack>
    </VStack>
  );
}

function Discovery({lead}: {lead: LeadDetail}) {
  if (!lead.discoveries.length) return <EmptyState title="No discovery record" isCompact />;
  return (
    <VStack gap={4}>
      <Text type="supporting">{BATCH_NOTE}</Text>
      <List hasDividers>
        {lead.discoveries.map((d, i) => (
          <ListItem
            key={i} itemKey={i} align="start"
            label={<Text weight="bold">{d.keyword ?? 'No keyword recorded'}</Text>}
            description={
              <VStack gap={0.5}>
                <Text type="supporting">Search: {orNone(d.search_query)}{d.location ? ` · ${d.location}` : ''}</Text>
                <Text type="supporting">Found: {timeWithPrecision(d.discovered_at, d.time_precision)}</Text>
                {d.source && (
                  <HStack gap={1} wrap="wrap">
                    <Text type="supporting">Source: {d.source.kind}{d.source.ref_id ? ` #${d.source.ref_id}` : ''} ·</Text>
                    <External href={d.source.url}>{d.source.label ?? 'Open source'}</External>
                  </HStack>
                )}
              </VStack>
            }
          />
        ))}
      </List>
    </VStack>
  );
}

function Emails({lead}: {lead: LeadDetail}) {
  if (!lead.emails.length) return <EmptyState title="No email drafts" isCompact />;
  return (
    <VStack gap={4}>
      <Banner status="info" title="Drafts only. Nothing has been sent." description="[Your Name] is a placeholder to replace before any email is sent. Sending arrives in a later stage." collapsible={false} />
      {lead.emails.map(e => (
        <Section key={e.id} variant="section" padding={4} dividers={['top']}>
          <VStack gap={3}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <StackItem size="fill"><Text weight="bold">{e.subject}</Text></StackItem>
              <Badge label="Draft — not sent" variant="warning" />
            </HStack>
            <Text type="supporting">To: {e.to_email ?? 'No address'} · Created {formatTime(e.created_at)}</Text>
            <Lines text={e.body} />
          </VStack>
        </Section>
      ))}
    </VStack>
  );
}

function Activity({lead, onChanged}: {lead: LeadDetail; onChanged: () => void}) {
  const showToast = useToast();
  const [body, setBody] = useState('');
  const [error, setError] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const add = async (e: FormEvent) => {
    e.preventDefault();
    const text = body.trim();
    if (!text) { setError('Write a note first.'); return; }
    setIsSaving(true);
    setError('');
    try {
      await request(`/api/leads/${lead.id}/notes`, {method: 'POST', body: {body: text}});
      setBody('');
      showToast({body: 'Note added.'});
      onChanged();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setIsSaving(false);
    }
  };
  const by = (u: Person | null) => u?.name ?? 'System';
  return (
    <VStack gap={6}>
      {lead.can.edit ? (
        <form onSubmit={add} noValidate>
          <VStack gap={3}>
            <TextArea label="Add a note" value={body} onChange={setBody} rows={3} maxLength={5000}
              description="Notes are permanent: they can't be edited or deleted." status={error ? {type: 'error', message: error} : undefined} />
            <HStack><Button label="Add note" type="submit" variant="primary" isLoading={isSaving} /></HStack>
          </VStack>
        </form>
      ) : (
        <Text type="supporting">Your role can read notes on this lead but not add them.</Text>
      )}
      <VStack gap={2}>
        <Heading level={3}>Notes</Heading>
        {lead.notes.length ? (
          <List hasDividers>
            {lead.notes.map(n => (
              <ListItem key={n.id} itemKey={n.id} align="start" label={<Text weight="bold">{by(n.user)}</Text>}
                description={<VStack gap={1}><Text type="supporting">{formatTime(n.created_at)}</Text><Lines text={n.body} /></VStack>} />
            ))}
          </List>
        ) : <Text type="supporting">No notes yet.</Text>}
      </VStack>
      <VStack gap={2}>
        <Heading level={3}>Activity</Heading>
        {lead.activity.length ? (
          <List hasDividers>
            {lead.activity.map((a, i) => (
              <ListItem key={i} itemKey={i} align="start" label={<Text>{describeActivity(a)}</Text>}
                description={<Text type="supporting">{by(a.user)} · {formatTime(a.at)}</Text>} />
            ))}
          </List>
        ) : <Text type="supporting">No changes yet.</Text>}
      </VStack>
    </VStack>
  );
}

export default function LeadProfile() {
  const {id} = useParams();
  const [sp, setSp] = useSearchParams();
  const tab = TABS.some(t => t.value === sp.get('tab')) ? sp.get('tab')! : 'overview';
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [assignees, setAssignees] = useState<Person[]>([]);

  const load = useCallback(() => {
    setError(null);
    request<LeadDetail>(`/api/leads/${encodeURIComponent(id ?? '')}`).then(setLead).catch(setError);
  }, [id]);
  useEffect(load, [load]);
  useEffect(() => {
    if (lead?.can.assign) request<Facets>('/api/leads/facets').then(f => setAssignees(f.assignees)).catch(() => setAssignees([]));
  }, [lead?.can.assign]);

  if (error) return <ErrorState error={error} title="Could not load this lead" onRetry={load} />;
  if (!lead) return <Spinner label="Loading lead" />;

  return (
    <VStack gap={6}>
      <Breadcrumbs>
        <BreadcrumbItem href="/leads">Leads</BreadcrumbItem>
        <BreadcrumbItem isCurrent>{lead.company.name}</BreadcrumbItem>
      </Breadcrumbs>
      <HStack gap={4} wrap="wrap" vAlign="end">
        <StackItem size="fill">
          <VStack gap={1}>
            <Heading level={1}>{lead.company.name}</Heading>
            <Text type="supporting">
              Score {strengthText(lead.score, lead.strength)} · {lead.company.industry_group} · {lead.company.city ?? 'City not recorded'} · {STATUS_LABEL[lead.state.status] ?? lead.state.status}
            </Text>
          </VStack>
        </StackItem>
        <LeadStateControls leadId={lead.id} state={lead.state} can={lead.can} assignees={assignees} onChanged={load} />
      </HStack>
      <TabList value={tab} onChange={v => setSp(new URLSearchParams(v === 'overview' ? {} : {tab: v}), {replace: true})} hasDivider>
        {TABS.map(t => <Tab key={t.value} value={t.value} label={t.label} />)}
      </TabList>
      {tab === 'overview' && <Overview lead={lead} />}
      {tab === 'contacts' && <Contacts lead={lead} />}
      {tab === 'score' && <Score lead={lead} />}
      {tab === 'research' && <Research lead={lead} />}
      {tab === 'discovery' && <Discovery lead={lead} />}
      {tab === 'emails' && <Emails lead={lead} />}
      {tab === 'activity' && <Activity lead={lead} onChanged={load} />}
    </VStack>
  );
}
