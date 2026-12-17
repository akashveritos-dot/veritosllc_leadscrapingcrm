import {useCallback, useEffect, useMemo, useState, type MouseEvent} from 'react';
import {useSearchParams} from 'react-router';
import {Button} from '@astryxdesign/core/Button';
import {Drawer} from '@astryxdesign/core/Drawer';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {MultiSelector} from '@astryxdesign/core/MultiSelector';
import {NumberInput} from '@astryxdesign/core/NumberInput';
import {Pagination} from '@astryxdesign/core/Pagination';
import {Section} from '@astryxdesign/core/Section';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Table, pixel, proportional, useTableSortable, type TableColumn} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Token} from '@astryxdesign/core/Token';
import {AdjustmentsHorizontalIcon} from '@heroicons/react/24/outline';
import {useIsNarrow} from '../../app/responsive';
import {ErrorState} from '../../app/states';
import {num, request} from '../../lib/api';
import {FoundDate, LeadStateControls, strengthText, type Facet, type Facets, type LeadDetail, type LeadRow} from './leadParts';
import {
  FILTER_LABEL, PAGE_SIZES, STATUS_LABEL, VALUE_LABEL, apiQuery, chips, clearFilters, readView, removeValue, setParam,
  type FilterKey, type SortKey,
} from './leadQuery';

type Page = {items: LeadRow[]; total: number; page: number; page_size: number};

const opts = (facets: Facet[] | undefined, key?: FilterKey) =>
  (facets ?? []).map(f => ({value: f.value, label: `${(key && VALUE_LABEL[key]?.[f.value]) ?? f.value} (${num(f.count)})`}));

/** Quick look at one lead, with a link to the full profile. */
function LeadPeek({id, assignees, onChanged}: {id: number; assignees: Facets['assignees']; onChanged: () => void}) {
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const load = useCallback(() => {
    setError(null);
    request<LeadDetail>(`/api/leads/${id}`).then(setLead).catch(setError);
  }, [id]);
  useEffect(load, [load]);
  if (error) return <ErrorState error={error} title="Could not load this lead" onRetry={load} />;
  if (!lead) return <Spinner label="Loading lead" />;
  const c = lead.company;
  const contact = lead.contacts[0];
  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={2}>{c.name}</Heading>
        <Text type="supporting">{c.industry} · {c.industry_group}</Text>
      </VStack>
      <LeadStateControls leadId={lead.id} state={lead.state} can={lead.can} assignees={assignees} onChanged={() => { load(); onChanged(); }} />
      <MetadataList>
        <MetadataListItem label="Score">{strengthText(lead.score, lead.strength)} (original, not rescored)</MetadataListItem>
        <MetadataListItem label="City">{[c.city, c.state].filter(Boolean).join(', ') || 'Not recorded'}</MetadataListItem>
        <MetadataListItem label="Phone">{c.phone ?? 'Not recorded'}</MetadataListItem>
        <MetadataListItem label="Website">{c.website ? <Link href={c.website} target="_blank" rel="noopener noreferrer">{c.website}</Link> : 'None found'}</MetadataListItem>
        <MetadataListItem label="Contact">{contact ? `${contact.name}${contact.title ? `, ${contact.title}` : ''}` : 'No person named'}</MetadataListItem>
        <MetadataListItem label="Email">{contact?.email ? `${contact.email} (not verified)` : 'No email'}</MetadataListItem>
        <MetadataListItem label="First found"><FoundDate at={lead.first_found.at} precision={lead.first_found.precision} /></MetadataListItem>
      </MetadataList>
      <Button label="Open full profile" variant="primary" href={`/leads/${lead.id}`} />
    </VStack>
  );
}

export default function LeadsPage() {
  const [sp, setSp] = useSearchParams();
  const isNarrow = useIsNarrow();
  const view = readView(sp);
  const query = apiQuery(sp);
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [reload, setReload] = useState(0);
  const [facets, setFacets] = useState<Facets | null>(null);
  const [showFilters, setShowFilters] = useState(false);
  const [peek, setPeek] = useState<number | null>(null);
  const [qDraft, setQDraft] = useState(view.q);

  const update = useCallback((next: URLSearchParams) => setSp(next, {replace: true}), [setSp]);

  useEffect(() => { request<Facets>('/api/leads/facets').then(setFacets).catch(() => setFacets(null)); }, []);

  // Keep the box in step when the URL changes elsewhere (chip removed, "Clear all", back button).
  useEffect(() => setQDraft(d => (d.trim() === view.q ? d : view.q)), [view.q]);
  // Debounced search: one URL change after typing pauses.
  useEffect(() => {
    if (qDraft.trim() === view.q.trim()) return;
    const t = setTimeout(() => update(setParam(sp, 'q', qDraft.trim() || null)), 300);
    return () => clearTimeout(t);
  }, [qDraft, view.q, sp, update]);

  useEffect(() => {
    let live = true;
    setIsLoading(true);
    request<Page>(`/api/leads?${query}`)
      .then(d => { if (live) { setData(d); setError(null); } })
      .catch(e => { if (live) setError(e); })
      .finally(() => { if (live) setIsLoading(false); });
    return () => { live = false; };
  }, [query, reload]);

  const names = useMemo(() => Object.fromEntries((facets?.assignees ?? []).map(a => [String(a.id), a.name])), [facets]);
  const active = chips(sp, names);
  const filterCount = active.filter(c => c.key !== 'q').length;

  const sortable = useTableSortable<LeadRow>({
    sort: [{sortKey: view.sort, direction: view.dir === 'asc' ? 'ascending' : 'descending'}],
    allowUnsortedState: false,
    onSortChange: s => {
      const next = s[0];
      if (!next) return;
      update(setParam(setParam(sp, 'sort', next.sortKey as SortKey), 'dir', next.direction === 'ascending' ? 'asc' : 'desc'));
    },
  });

  const open = (e: MouseEvent, id: number) => {
    if (isNarrow || e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return; // phone or new tab: follow the link
    e.preventDefault();
    setPeek(id);
  };

  const columns: TableColumn<LeadRow>[] = [
    {
      key: 'score', header: 'Score', width: pixel(128), sortable: true,
      renderCell: l => <VStack gap={0}><Text weight="bold">{l.score}</Text><Text type="supporting">{l.strength}</Text></VStack>,
    },
    {
      key: 'company', header: 'Company', width: proportional(2, {minWidth: 220}), sortable: true,
      renderCell: l => (
        <VStack gap={0}>
          <Link href={`/leads/${l.id}`} onClick={e => open(e, l.id)}>{l.company}</Link>
          <Text type="supporting" maxLines={1}>{l.contact_name ? `${l.contact_name}${l.contact_title ? `, ${l.contact_title}` : ''}` : 'No person named'}</Text>
        </VStack>
      ),
    },
    {key: 'city', header: 'City', width: pixel(140), sortable: true, renderCell: l => <Text>{l.city || 'Not recorded'}</Text>},
    {
      key: 'industry', header: 'Industry', width: proportional(1.5, {minWidth: 180}), sortable: true,
      renderCell: l => <VStack gap={0}><Text maxLines={1}>{l.industry}</Text><Text type="supporting" maxLines={1}>{l.industry_group}</Text></VStack>,
    },
    {key: 'first_found', header: 'First found', width: pixel(184), sortable: true, renderCell: l => <FoundDate at={l.first_found_at} precision={l.first_found_precision} />},
    {key: 'status', header: 'Status', width: pixel(128), sortable: true, renderCell: l => <Text>{STATUS_LABEL[l.status] ?? l.status}</Text>},
    {key: 'assigned', header: 'Assigned to', width: pixel(140), renderCell: l => <Text type="supporting">{l.assigned_to?.name ?? 'Unassigned'}</Text>},
  ];

  const multi = (key: FilterKey, facet: Facet[] | undefined, search = false) => (
    <MultiSelector
      label={FILTER_LABEL[key]} size="sm" width={220} hasClear hasSearch={search} placeholder="Any"
      value={sp.getAll(key)} options={opts(facet, key)} onChange={v => update(setParam(sp, key, v))}
    />
  );
  const single = (key: FilterKey, options: {value: string; label: string}[]) => (
    <Selector
      label={FILTER_LABEL[key]} size="sm" width={200} hasClear placeholder="Any"
      value={sp.get(key)} options={options} onChange={v => update(setParam(sp, key, v))}
    />
  );
  const score = (key: 'min_score' | 'max_score') => (
    <NumberInput
      label={FILTER_LABEL[key]} size="sm" min={0} max={100} hasClear
      value={sp.get(key) ? Number(sp.get(key)) : null}
      onChange={(v: number | null) => update(setParam(sp, key, v == null ? null : String(Math.round(v))))}
    />
  );

  const empty = (
    <EmptyState
      title="No leads match these filters"
      description="Remove a filter or search for something shorter."
      actions={<Button label="Clear all filters" variant="secondary" onClick={() => update(clearFilters(sp))} />}
      isCompact
    />
  );

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Leads</Heading>
        <Text type="supporting">Imported leads with their original scores. Status, assignment and notes are stored separately; the imported records never change.</Text>
      </VStack>

      <HStack gap={3} wrap="wrap" vAlign="end">
        <StackItem size="fill">
          <TextInput label="Search leads" isLabelHidden type="search" placeholder="Search company, city, industry, phone or contact" value={qDraft} onChange={setQDraft} hasClear startIcon="search" />
        </StackItem>
        <Button
          label={showFilters ? 'Hide filters' : filterCount ? `Filters (${filterCount})` : 'Filters'} variant="secondary"
          icon={<Icon icon={AdjustmentsHorizontalIcon} />} onClick={() => setShowFilters(s => !s)}
        />
      </HStack>

      {showFilters && (
        <Section variant="muted" padding={4}>
          <HStack gap={4} wrap="wrap" vAlign="end">
            {multi('group', facets?.groups)}
            {multi('industry', facets?.industries, true)}
            {multi('city', facets?.cities, true)}
            {multi('strength', facets?.strengths)}
            {multi('status', facets?.statuses)}
            {single('list', opts(facets?.lists, 'list'))}
            {single('assigned', [{value: 'me', label: 'Assigned to me'}, {value: 'none', label: 'Unassigned'}, ...(facets?.assignees ?? []).map(a => ({value: String(a.id), label: a.name}))])}
            {single('email', opts(facets?.email, 'email'))}
            {single('website', opts(facets?.website, 'website'))}
            {single('owner', opts(facets?.owner, 'owner'))}
            {score('min_score')}
            {score('max_score')}
          </HStack>
        </Section>
      )}

      {active.length > 0 && (
        <HStack gap={2} wrap="wrap" vAlign="center">
          {active.map(c => (
            <Token key={`${c.key}=${c.value}`} label={c.label} size="sm" onRemove={() => update(c.key === 'q' ? setParam(sp, 'q', null) : removeValue(sp, c.key, c.value))} />
          ))}
          <Button label="Clear all" variant="ghost" size="sm" onClick={() => update(clearFilters(sp))} />
        </HStack>
      )}

      {error ? (
        <ErrorState error={error} title="Could not load leads" onRetry={() => setReload(r => r + 1)} />
      ) : !data ? (
        <Spinner label="Loading leads" />
      ) : (
        <VStack gap={4}>
          <HStack gap={2} vAlign="center">
            <Text type="supporting">{num(data.total)} {data.total === 1 ? 'lead' : 'leads'}{active.length ? ' match' : ''}</Text>
            {isLoading && <Spinner size="sm" label="Updating" />}
          </HStack>
          {isNarrow ? (
            data.items.length === 0 ? empty : (
              <List hasDividers>
                {data.items.map(l => (
                  <ListItem
                    key={l.id} itemKey={l.id} align="start" href={`/leads/${l.id}`}
                    label={<Text weight="bold">{l.company}</Text>}
                    description={
                      <VStack gap={0.5}>
                        <Text type="supporting">{[l.city, l.industry_group].filter(Boolean).join(' · ')}</Text>
                        <Text type="supporting">Score {strengthText(l.score, l.strength)} · {STATUS_LABEL[l.status] ?? l.status}</Text>
                      </VStack>
                    }
                  />
                ))}
              </List>
            )
          ) : (
            <Table<LeadRow> data={data.items} columns={columns} idKey="id" dividers="rows" hasHover plugins={{sortable}} emptyState={empty} />
          )}
          {data.total > 0 && (
            <Pagination
              page={view.page} totalItems={data.total} pageSize={view.pageSize} pageSizeOptions={PAGE_SIZES} label="Lead pages"
              onChange={p => update(setParam(sp, 'page', String(p)))}
              onPageSizeChange={s => update(setParam(sp, 'page_size', String(s)))}
            />
          )}
        </VStack>
      )}

      <Drawer isOpen={peek !== null} onOpenChange={o => !o && setPeek(null)} label="Lead details" width={480} padding={6}>
        {peek !== null && (
          <VStack gap={4}>
            <LeadPeek id={peek} assignees={facets?.assignees ?? []} onChanged={() => setReload(r => r + 1)} />
            <Button label="Close" variant="secondary" onClick={() => setPeek(null)} />
          </VStack>
        )}
      </Drawer>
    </VStack>
  );
}
