import {useCallback, useEffect, useState} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Card} from '@astryxdesign/core/Card';
import {DropdownMenu} from '@astryxdesign/core/DropdownMenu';
import {Grid} from '@astryxdesign/core/Grid';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Switch} from '@astryxdesign/core/Switch';
import {Heading, Text} from '@astryxdesign/core/Text';
import {useToast} from '@astryxdesign/core/Toast';
import {ArrowsRightLeftIcon} from '@heroicons/react/24/outline';
import {useAuth} from '../../app/auth';
import {useIsNarrow} from '../../app/responsive';
import {ErrorState} from '../../app/states';
import {errorMessage, formatTime, num, request} from '../../lib/api';
import {LEAD_STATUS_VARIANT, leadsLink, type Ref} from '../crm';
import {StrengthBadge} from '../crmParts';
import {STATUSES, STATUS_LABEL} from '../leads/leadQuery';

type Card_ = {id: number; company: string; score: number; strength: string; city: string | null; assigned_to: Ref | null; next_task_due: string | null};
type Stage = {status: string; count: number; items: Card_[]};

function Column({stage, canMove, onMove}: {stage: Stage; canMove: boolean; onMove: (c: Card_, to: string) => void}) {
  return (
    <Card padding={3}>
      <VStack gap={2}>
        <HStack gap={2} vAlign="center">
          <StackItem size="fill"><Heading level={2}>{STATUS_LABEL[stage.status] ?? stage.status}</Heading></StackItem>
          <Badge label={num(stage.count)} variant={LEAD_STATUS_VARIANT[stage.status] ?? 'neutral'} />
        </HStack>
        {stage.items.length === 0 ? <Text type="supporting">No leads here.</Text> : (
          <List hasDividers density="compact">
            {stage.items.map(c => (
              <ListItem
                key={c.id} itemKey={c.id} align="start"
                label={<Link href={`/leads/${c.id}`}>{c.company}</Link>}
                description={
                  <VStack gap={0.5}>
                    <StrengthBadge score={c.score} strength={c.strength} />
                    <Text type="supporting">{c.city ?? 'City not recorded'} · {c.assigned_to?.name ?? 'Unassigned'}</Text>
                    {c.next_task_due && <Text type="supporting">Next task {formatTime(c.next_task_due, true)}</Text>}
                  </VStack>
                }
                endContent={canMove && (
                  <DropdownMenu
                    button={{label: `Move ${c.company}`, variant: 'ghost', size: 'sm', icon: <Icon icon={ArrowsRightLeftIcon} size="sm" />, isIconOnly: true}}
                    hasChevron={false} alignment="end"
                    items={STATUSES.filter(s => s !== stage.status).map(s => ({label: `Move to ${STATUS_LABEL[s]}`, onClick: () => onMove(c, s)}))}
                  />
                )}
              />
            ))}
          </List>
        )}
        {stage.count > stage.items.length && <Link href={leadsLink('status', stage.status)}>Show all {num(stage.count)}</Link>}
      </VStack>
    </Card>
  );
}

export default function PipelinePage() {
  const {can} = useAuth();
  const showToast = useToast();
  const isNarrow = useIsNarrow();
  const [mine, setMine] = useState(false);
  const [stages, setStages] = useState<Stage[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [focus, setFocus] = useState('new');

  const load = useCallback(() => {
    setError(null);
    request<{stages: Stage[]}>(`/api/pipeline?mine=${mine}&per_stage=20`).then(r => setStages(r.stages)).catch(setError);
  }, [mine]);
  useEffect(load, [load]);

  const move = async (c: Card_, to: string) => {
    try {
      await request(`/api/leads/${c.id}/state`, {method: 'PATCH', body: {status: to}});
      showToast({body: `${c.company} moved to ${STATUS_LABEL[to]}.`});
      load();
    } catch (err) {
      showToast({body: `${c.company}: ${errorMessage(err)}`, type: 'error'});
    }
  };

  if (error) return <ErrorState error={error} title="Could not load the pipeline" onRetry={load} />;
  if (!stages) return <Spinner label="Loading pipeline" />;
  const canMove = can('leads.write');
  const shown = isNarrow ? stages.filter(s => s.status === focus) : stages;

  return (
    <VStack gap={6}>
      <HStack gap={3} wrap="wrap" vAlign="end">
        <StackItem size="fill">
          <VStack gap={1}>
            <Heading level={1}>Pipeline</Heading>
            <Text type="supporting">Leads by status. Use the move menu on a lead to change its status{canMove ? '' : ' (your role can only view)'}.</Text>
          </VStack>
        </StackItem>
        <Switch label="Only my leads" value={mine} onChange={setMine} />
      </HStack>
      {isNarrow && (
        <Selector label="Stage" value={focus} onChange={v => v && setFocus(v)}
          options={stages.map(s => ({value: s.status, label: `${STATUS_LABEL[s.status] ?? s.status} (${num(s.count)})`}))} />
      )}
      <Grid columns={{minWidth: 280, max: 3}} gap={4}>
        {shown.map(s => <Column key={s.status} stage={s} canMove={canMove} onMove={(c, to) => void move(c, to)} />)}
      </Grid>
    </VStack>
  );
}
