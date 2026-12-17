import {useEffect, useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {CodeBlock} from '@astryxdesign/core/CodeBlock';
import {DateRangeInput, type DateRange} from '@astryxdesign/core/DateRangeInput';
import {Drawer} from '@astryxdesign/core/Drawer';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {List, ListItem} from '@astryxdesign/core/List';
import {MetadataList, MetadataListItem} from '@astryxdesign/core/MetadataList';
import {Pagination} from '@astryxdesign/core/Pagination';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Table, pixel, proportional, type TableColumn} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useIsNarrow} from '../../app/responsive';
import {ErrorState} from '../../app/states';
import {formatTime, num, request} from '../../lib/api';

type Entry = {
  id: number; at: string; user_id: number | null; user_email: string | null; action: string;
  entity_type: string | null; entity_id: string | null; before: unknown; after: unknown; ip: string | null;
};
type PageData = {items: Entry[]; total: number; page: number; page_size: number};

const PAGE_SIZE = 50;

/** Query string for /api/audit. Dates are local calendar days, sent as UTC instants; `to` covers the whole end day. */
export function auditQuery(action: string, range: DateRange | null, page: number): string {
  const q = new URLSearchParams({page: String(page), page_size: String(PAGE_SIZE)});
  if (action.trim()) q.set('action', action.trim());
  if (range) {
    q.set('from', new Date(`${range.start}T00:00:00`).toISOString());
    q.set('to', new Date(`${range.end}T23:59:59.999`).toISOString());
  }
  return q.toString();
}

const who = (e: Entry) => e.user_email ?? (e.user_id === null ? 'Anonymous' : `User #${e.user_id}`);
const entity = (e: Entry) => (e.entity_type ? `${e.entity_type}${e.entity_id ? ` #${e.entity_id}` : ''}` : 'None');

function Snapshot({title, value}: {title: string; value: unknown}) {
  return (
    <VStack gap={2}>
      <Heading level={3}>{title}</Heading>
      {value == null
        ? <Text type="supporting">None recorded</Text>
        : <CodeBlock code={JSON.stringify(value, null, 2)} language="json" width="100%" isWrapped />}
    </VStack>
  );
}

export default function AuditPage() {
  const [action, setAction] = useState('');
  const [range, setRange] = useState<DateRange | null>(null);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<PageData | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [reloadKey, setReloadKey] = useState(0);
  const [open, setOpen] = useState<Entry | null>(null);
  const isNarrow = useIsNarrow();

  useEffect(() => {
    let live = true;
    setIsLoading(true);
    // Short pause so typing in the action filter sends one request, not one per key.
    const t = setTimeout(() => {
      request<PageData>(`/api/audit?${auditQuery(action, range, page)}`)
        .then(d => { if (live) { setData(d); setError(null); } })
        .catch(e => { if (live) setError(e); })
        .finally(() => { if (live) setIsLoading(false); });
    }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [action, range, page, reloadKey]);

  const filtered = action.trim() !== '' || range !== null;
  const details = (e: Entry) => <Button label={`Details for ${e.action} at ${formatTime(e.at)}`} variant="secondary" size="sm" onClick={() => setOpen(e)}>View</Button>;
  const empty = <EmptyState title={filtered ? 'No entries match these filters' : 'No audit entries yet'} description={filtered ? 'Try a shorter action text or a wider date range.' : undefined} isCompact />;

  const columns: TableColumn<Entry>[] = [
    {key: 'at', header: 'Time', width: pixel(200), renderCell: e => <Text>{formatTime(e.at, true)}</Text>},
    {key: 'action', header: 'Action', width: proportional(1), renderCell: e => <Text weight="bold" maxLines={1}>{e.action}</Text>},
    {key: 'user', header: 'User', width: proportional(1), renderCell: e => <Text color="secondary" maxLines={1}>{who(e)}</Text>},
    {key: 'entity', header: 'Record', width: pixel(140), renderCell: e => <Text maxLines={1}>{entity(e)}</Text>},
    {key: 'ip', header: 'IP address', width: pixel(140), renderCell: e => <Text type="supporting">{e.ip ?? 'Not recorded'}</Text>},
    {
      key: 'details', header: 'Details', width: pixel(104),
      renderCell: e => details(e),
    },
  ];


  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Audit log</Heading>
        <Text type="supporting">Every sign-in, permission refusal and user change, newest first. Entries cannot be edited or deleted.</Text>
      </VStack>
      <HStack gap={4} wrap="wrap" vAlign="end">
        <TextInput label="Action contains" type="search" placeholder="e.g. auth.login_failed" value={action} hasClear
          onChange={v => { setAction(v); setPage(1); }} />
        <DateRangeInput label="Date range" value={range} onChange={v => { setRange(v); setPage(1); }} />
        {filtered && <Button label="Clear filters" variant="ghost" onClick={() => { setAction(''); setRange(null); setPage(1); }} />}
      </HStack>
      {error ? (
        <ErrorState error={error} title="Could not load the audit log" onRetry={() => setReloadKey(k => k + 1)} />
      ) : !data ? (
        <Spinner label="Loading audit log" />
      ) : (
        <VStack gap={4}>
          <HStack gap={2} vAlign="center">
            <Text type="supporting">{num(data.total)} {data.total === 1 ? 'entry' : 'entries'}{filtered ? ' match the filters' : ''}</Text>
            {isLoading && <Spinner size="sm" label="Updating" />}
          </HStack>
          {!isNarrow ? (
            <Table<Entry>
              data={data.items} columns={columns} idKey="id" density="compact" dividers="rows" textOverflow="truncate" hasHover emptyState={empty}
            />
          ) : data.items.length === 0 ? empty : (
            <List hasDividers>
              {data.items.map(e => (
                <ListItem
                  key={e.id} itemKey={e.id} align="start"
                  label={<Text weight="bold">{e.action}</Text>}
                  description={<VStack gap={0.5}><Text type="supporting">{formatTime(e.at, true)}</Text><Text type="supporting">{who(e)}</Text></VStack>}
                  endContent={details(e)}
                />
              ))}
            </List>
          )}
          {data.total > PAGE_SIZE && <Pagination page={page} onChange={setPage} totalItems={data.total} pageSize={PAGE_SIZE} label="Audit log pages" />}
        </VStack>
      )}
      <Drawer isOpen={open !== null} onOpenChange={o => !o && setOpen(null)} label="Audit entry details" width={560} padding={6}>
        {open && (
          <VStack gap={6}>
            <VStack gap={1}>
              <Heading level={2}>{open.action}</Heading>
              <Text type="supporting">{formatTime(open.at)}</Text>
            </VStack>
            <MetadataList>
              <MetadataListItem label="Entry">#{open.id}</MetadataListItem>
              <MetadataListItem label="User">{who(open)}</MetadataListItem>
              <MetadataListItem label="Record">{entity(open)}</MetadataListItem>
              <MetadataListItem label="IP address">{open.ip ?? 'Not recorded'}</MetadataListItem>
            </MetadataList>
            <Snapshot title="Before" value={open.before} />
            <Snapshot title="After" value={open.after} />
            <HStack hAlign="end"><Button label="Close" variant="secondary" onClick={() => setOpen(null)} /></HStack>
          </VStack>
        )}
      </Drawer>
    </VStack>
  );
}
