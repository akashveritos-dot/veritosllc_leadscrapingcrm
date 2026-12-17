import {useCallback, useEffect, useState} from 'react';
import {useSearchParams} from 'react-router';
import {Card} from '@astryxdesign/core/Card';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Switch} from '@astryxdesign/core/Switch';
import {Heading, Text} from '@astryxdesign/core/Text';
import {ErrorState} from '../../app/states';
import {num, request} from '../../lib/api';
import type {Task} from '../crm';
import {TaskList} from '../crmParts';

const DUE = [
  {value: 'overdue', label: 'Overdue'},
  {value: 'today', label: 'Today'},
  {value: 'week', label: 'This week'},
  {value: 'open', label: 'All open'},
  {value: 'done', label: 'Done'},
] as const;
type Counts = Partial<Record<(typeof DUE)[number]['value'], number>>;

export default function FollowUpsPage() {
  const [sp, setSp] = useSearchParams();
  const due = DUE.some(d => d.value === sp.get('due')) ? sp.get('due')! : 'open';
  const mine = sp.get('mine') !== 'false';
  const [data, setData] = useState<{items: Task[]; counts: Counts} | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    setError(null);
    request<{items: Task[]; counts: Counts}>(`/api/tasks?due=${due}&mine=${mine}`).then(setData).catch(setError);
  }, [due, mine]);
  useEffect(load, [load]);

  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(sp);
    if (value == null) next.delete(key); else next.set(key, value);
    setSp(next, {replace: true});
  };

  return (
    <VStack gap={6}>
      <HStack gap={3} wrap="wrap" vAlign="end">
        <StackItem size="fill">
          <VStack gap={1}>
            <Heading level={1}>Follow-ups</Heading>
            <Text type="supporting">Calls, meetings and reminders on your leads. Add new ones from a lead's profile.</Text>
          </VStack>
        </StackItem>
        <Switch label="Only mine" value={mine} onChange={v => set('mine', v ? null : 'false')} />
      </HStack>
      <SegmentedControl label="Due" value={due} onChange={v => set('due', v)}>
        {DUE.map(d => (
          <SegmentedControlItem key={d.value} value={d.value}
            label={d.value !== 'done' && data?.counts[d.value] != null ? `${d.label} (${num(data.counts[d.value])})` : d.label} />
        ))}
      </SegmentedControl>
      {error ? <ErrorState error={error} title="Could not load follow-ups" onRetry={load} />
        : !data ? <Spinner label="Loading follow-ups" />
        : <Card padding={4}><TaskList tasks={data.items} onChanged={load} empty={due === 'overdue' ? 'Nothing overdue. Well done.' : 'No tasks in this view.'} /></Card>}
    </VStack>
  );
}
