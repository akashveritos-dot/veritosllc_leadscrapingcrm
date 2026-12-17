import {lazy, Suspense, useCallback, useEffect, useState} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Grid} from '@astryxdesign/core/Grid';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Table, type TableColumn} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {useAuth} from '../../app/auth';
import {ErrorState} from '../../app/states';
import {formatTime, num, request} from '../../lib/api';
import {
  ACTIVITY_SERIES, STRENGTH_VARIANT, actionLabel, activityTotals, dayLabel, leadsLink,
  type ActivityDay, type LeadRef, type Ref, type Task,
} from '../crm';
import {TaskList} from '../crmParts';
import {STATUS_LABEL} from '../leads/leadQuery';

const ActivityChart = lazy(() => import('./ActivityChart'));

type Bucket = {label: string; count: number; strong?: number; contacted?: number};
type Dashboard = {
  kpis: Record<string, number>;
  by_strength: Bucket[]; by_group: Bucket[]; by_city: Bucket[]; by_status: Bucket[];
  activity: ActivityDay[]; my_tasks: Task[]; recent: {at: string; user: Ref | null; action: string; lead: LeadRef | null}[];
};

const PROGRESS: Record<string, 'success' | 'accent' | 'warning' | 'neutral'> = {success: 'success', info: 'accent', warning: 'warning', neutral: 'neutral', error: 'warning'};

/** A KPI tile; the whole tile's title links to the matching filtered view. */
function Kpi({label, value, href, note, isAlert = false}: {label: string; value: number | undefined; href: string; note?: string; isAlert?: boolean}) {
  return (
    <Card padding={4}>
      <VStack gap={1}>
        <HStack gap={2} vAlign="center">
          <StackItem size="fill"><Link href={href}>{label}</Link></StackItem>
          {isAlert && (value ?? 0) > 0 && <Badge label="Needs attention" variant="error" />}
        </HStack>
        <Text type="display-3">{num(value)}</Text>
        {note && <Text type="supporting">{note}</Text>}
      </VStack>
    </Card>
  );
}

/** Horizontal bars as linked rows: label, bar, count. The rows are their own text alternative. */
function Bars({title, rows, link, labelOf = l => l, variantOf}: {
  title: string; rows: Bucket[]; link: (b: Bucket) => string; labelOf?: (l: string) => string; variantOf?: (b: Bucket) => 'success' | 'accent' | 'warning' | 'neutral';
}) {
  const max = Math.max(1, ...rows.map(r => r.count));
  return (
    <Card padding={4}>
      <VStack gap={3}>
        <Heading level={2}>{title}</Heading>
        {rows.length === 0 ? <Text type="supporting">No data yet.</Text> : (
          <VStack gap={3}>
            {rows.map(r => (
              <VStack key={r.label} gap={1}>
                <HStack gap={2} vAlign="center">
                  <StackItem size="fill"><Link href={link(r)}>{labelOf(r.label)}</Link></StackItem>
                  <Text weight="bold">{num(r.count)}</Text>
                </HStack>
                <ProgressBar label={`${labelOf(r.label)}: ${num(r.count)}`} isLabelHidden value={r.count} max={max} variant={variantOf?.(r) ?? 'accent'} />
                {r.strong != null && <Text type="supporting">{num(r.strong)} strong or better · {num(r.contacted ?? 0)} contacted</Text>}
              </VStack>
            ))}
          </VStack>
        )}
      </VStack>
    </Card>
  );
}

export default function DashboardPage() {
  const {user} = useAuth();
  const [days, setDays] = useState('30');
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [asTable, setAsTable] = useState(false);

  const load = useCallback(() => {
    setError(null);
    request<Dashboard>(`/api/dashboard?days=${days}`).then(setData).catch(setError);
  }, [days]);
  useEffect(load, [load]);

  if (error) return <ErrorState error={error} title="Could not load the dashboard" onRetry={load} />;
  if (!data) return <Spinner label="Loading dashboard" />;
  const k = data.kpis;
  const totals = activityTotals(data.activity);
  const activityColumns: TableColumn<ActivityDay & {id: string}>[] = [
    {key: 'date', header: 'Day', renderCell: d => <Text>{dayLabel(d.date)}</Text>},
    ...ACTIVITY_SERIES.map(s => ({key: s.key, header: s.label, align: 'end' as const, renderCell: (d: ActivityDay) => <Text>{num(d[s.key])}</Text>})),
  ];

  return (
    <VStack gap={6}>
      <HStack gap={3} wrap="wrap" vAlign="end">
        <StackItem size="fill">
          <VStack gap={1}>
            <Heading level={1}>Dashboard</Heading>
            <Text type="supporting">Welcome back, {user!.name}. Every number links to the leads behind it.</Text>
          </VStack>
        </StackItem>
        <SegmentedControl label="Activity period" value={days} onChange={setDays} size="sm">
          <SegmentedControlItem value="7" label="7 days" />
          <SegmentedControlItem value="30" label="30 days" />
          <SegmentedControlItem value="90" label="90 days" />
        </SegmentedControl>
      </HStack>

      <Grid columns={{minWidth: 200, max: 4}} gap={4}>
        <Kpi label="Total leads" value={k.total_leads} href="/leads" note={`${num(k.assigned)} assigned`} />
        <Kpi label="Very strong" value={k.very_strong} href={leadsLink('strength', 'Very Strong')} note={`${num(k.strong)} more are strong`} />
        <Kpi label="Contacted" value={k.contacted} href={leadsLink('status', 'contacted')} note={`${num(k.qualified)} qualified`} />
        <Kpi label="Overdue follow-ups" value={k.tasks_overdue} href="/follow-ups?due=overdue" note={`${num(k.tasks_today)} due today`} isAlert />
        <Kpi label="Email drafts" value={k.drafts} href="/outreach?status=draft" note={`${num(k.approved)} approved, waiting to be sent by a person`} />
        <Kpi label="Qualified" value={k.qualified} href={leadsLink('status', 'qualified')} />
        <Kpi label="Due today" value={k.tasks_today} href="/follow-ups?due=today" />
        <Kpi label="New prospects" value={k.prospects_new} href="/lead-generation" note="Found by lead generation, not yet reviewed" />
      </Grid>

      <Card padding={4}>
        <VStack gap={3}>
          <HStack gap={3} wrap="wrap" vAlign="center">
            <StackItem size="fill"><Heading level={2}>Activity, last {days} days</Heading></StackItem>
            <Button label={asTable ? 'Show chart' : 'Show as table'} variant="ghost" size="sm" onClick={() => setAsTable(t => !t)} />
          </HStack>
          <Text type="supporting">
            {ACTIVITY_SERIES.map(s => `${num(totals[s.key])} ${s.label.toLowerCase()}`).join(' · ')}
          </Text>
          {asTable ? (
            <Table data={data.activity.map(d => ({...d, id: d.date}))} columns={activityColumns} idKey="id" density="compact" dividers="rows" />
          ) : (
            <Suspense fallback={<Spinner label="Loading chart" />}><ActivityChart days={data.activity} /></Suspense>
          )}
        </VStack>
      </Card>

      <Grid columns={{minWidth: 300, max: 2}} gap={4}>
        <Bars title="Lead strength" rows={data.by_strength} link={b => leadsLink('strength', b.label)}
          variantOf={b => PROGRESS[STRENGTH_VARIANT[b.label] ?? 'neutral']} />
        <Bars title="Status" rows={data.by_status} link={b => leadsLink('status', b.label)} labelOf={l => STATUS_LABEL[l] ?? l} />
        <Bars title="Industry groups" rows={data.by_group} link={b => leadsLink('group', b.label)} />
        <Bars title="Top cities" rows={data.by_city.slice(0, 10)} link={b => leadsLink('city', b.label)} />
      </Grid>

      <Grid columns={{minWidth: 300, max: 2}} gap={4}>
        <Card padding={4}>
          <VStack gap={3}>
            <HStack gap={2} vAlign="center">
              <StackItem size="fill"><Heading level={2}>My tasks</Heading></StackItem>
              <Link href="/follow-ups">All follow-ups</Link>
            </HStack>
            <TaskList tasks={data.my_tasks} onChanged={load} empty="Nothing due. Add tasks from a lead's profile." />
          </VStack>
        </Card>
        <Card padding={4}>
          <VStack gap={3}>
            <Heading level={2}>Recent activity</Heading>
            {data.recent.length === 0 ? <Text type="supporting">No activity yet.</Text> : (
              <List hasDividers>
                {data.recent.map((r, i) => (
                  <ListItem key={i} itemKey={i} align="start"
                    label={<Text>{r.user?.name ?? 'System'}: {actionLabel(r.action)}</Text>}
                    description={
                      <Text type="supporting">
                        {r.lead && <><Link href={`/leads/${r.lead.id}`}>{r.lead.company}</Link> · </>}{formatTime(r.at, true)}
                      </Text>
                    } />
                ))}
              </List>
            )}
          </VStack>
        </Card>
      </Grid>
    </VStack>
  );
}
