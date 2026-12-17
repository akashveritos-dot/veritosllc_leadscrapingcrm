import {useEffect, useState} from 'react';
import {Banner} from '@astryxdesign/core/Banner';
import {Card} from '@astryxdesign/core/Card';
import {Grid} from '@astryxdesign/core/Grid';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {Spinner} from '@astryxdesign/core/Spinner';
import {VStack} from '@astryxdesign/core/Stack';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {Table} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {ErrorState} from '../../app/states';
import {formatTime, getJson, num} from '../../lib/api';

type Report = {
  status: string; source: string; started_at: string | null; finished_at: string | null; rows_read: number; rows_imported: number;
  source_checksum_before: string; source_checksum_after: string; problems: string[]; duplicates: Record<string, number>;
  counts: Record<string, number>; by_list: Record<string, number>; by_strength: Record<string, number>;
  top_industries: {industry: string; leads: number}[]; time_precision: Record<string, number>;
  stats: {with_website: number; no_website: number; with_email: number; with_named_person: number; officer_unconfirmed: number; email_drafts: number};
};
type Row = {id: string; label: string; value: string};

const rows = (o: Record<string, number | string>) => Object.entries(o).map(([k, v]) => ({id: k, label: k, value: typeof v === 'number' ? num(v) : v}));
const cols = (a: string, b: string) => [{key: 'label', header: a}, {key: 'value', header: b, align: 'end' as const}];

function Kpi({label, value, note}: {label: string; value: string; note: string}) {
  return (
    <Card>
      <VStack gap={1}>
        <Text type="supporting">{label}</Text>
        <Text type="display-3">{value}</Text>
        <Text type="supporting">{note}</Text>
      </VStack>
    </Card>
  );
}

function Block({title, data, a, b}: {title: string; data: Row[]; a: string; b: string}) {
  return (
    <VStack gap={2}>
      <Heading level={3}>{title}</Heading>
      <Table<Row> data={data} columns={cols(a, b)} idKey="id" density="compact" />
    </VStack>
  );
}

export default function ImportReport() {
  const [r, setR] = useState<Report | null>(null);
  const [err, setErr] = useState<unknown>(null);
  useEffect(() => { getJson<Report>('/api/import/report').then(setR).catch(setErr); }, []);
  if (err) return <ErrorState error={err} title="Could not load the import report" />;
  if (!r) return <Spinner label="Loading import report" />;
  if (r.status === 'not_imported') return <Banner status="info" title="No import has run yet" />;
  const ok = r.status === 'done' && r.problems.length === 0 && r.source_checksum_before === r.source_checksum_after;
  const checks: Row[] = [
    {id: 'c1', label: 'Rows read from verified source', value: num(r.rows_read)},
    {id: 'c2', label: 'Rows in read-only baseline', value: num(r.counts.imported_leads)},
    {id: 'c3', label: 'Field-level mismatches', value: num(r.problems.length)},
    {id: 'c4', label: 'Source unchanged (checksum)', value: r.source_checksum_before === r.source_checksum_after ? `Yes (${r.source_checksum_after})` : 'NO'},
    ...Object.entries(r.duplicates).map(([k, v]) => ({id: k, label: `Duplicates by ${k}`, value: num(v)})),
  ];
  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Data import</Heading>
        <Text type="supporting">Stage 1: verified Florida leads copied into the CRM database. The original copy is read-only.</Text>
      </VStack>
      <Banner
        status={ok ? 'success' : 'error'}
        title={ok ? 'Import complete and verified' : 'Import needs attention'}
        description={ok ? `All ${num(r.rows_imported)} records match the source field by field.` : r.problems.slice(0, 5).join('; ')}
        collapsible={false}
      />
      <Grid columns={{minWidth: 200, max: 4}} gap={4}>
        <Kpi label="Companies" value={num(r.counts.companies)} note={`${num(r.by_list.top600)} top 600 · ${num(r.by_list.overflow)} overflow`} />
        <Kpi label="Contacts" value={num(r.counts.contacts)} note={`${num(r.stats.with_named_person)} named people · emails unverified`} />
        <Kpi label="Email drafts" value={num(r.counts.emails)} note="Status: draft · nothing sent" />
        <Kpi label="Field sources recorded" value={num(r.counts.field_provenance)} note="Each with status and source" />
      </Grid>
      <MetadataList columns="multi" title="Import run">
        <MetadataListItem label="Status"><StatusDot variant={ok ? 'success' : 'error'} label={r.status} /> <Text>{r.status}</Text></MetadataListItem>
        <MetadataListItem label="Source">{r.source}</MetadataListItem>
        <MetadataListItem label="Started">{formatTime(r.started_at)}</MetadataListItem>
        <MetadataListItem label="Finished">{formatTime(r.finished_at)}</MetadataListItem>
      </MetadataList>
      <Grid columns={{minWidth: 320, max: 2}} gap={6}>
        <Block title="Checks" data={checks} a="Check" b="Result" />
        <Block title="Lead strength" data={rows(r.by_strength)} a="Strength" b="Leads" />
        <Block title="Top industries" data={r.top_industries.map(x => ({id: x.industry, label: x.industry, value: num(x.leads)}))} a="Industry (estimated)" b="Companies" />
        <Block
          title="Discovery time precision"
          data={Object.entries(r.time_precision).map(([k, v]) => ({id: k, label: k === 'batch' ? 'Batch save time (not exact per company)' : 'Not recorded', value: num(v)}))}
          a="Precision" b="Leads"
        />
        <Block title="Data coverage" data={rows({'With checked website': r.stats.with_website, 'No website found': r.stats.no_website, 'With email (not delivery-tested)': r.stats.with_email, 'Officer named, role not confirmed': r.stats.officer_unconfirmed})} a="Field" b="Companies" />
        <Block title="Records created" data={rows(r.counts)} a="Table" b="Rows" />
      </Grid>
    </VStack>
  );
}
