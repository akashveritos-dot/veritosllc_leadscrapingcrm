import {useCallback, useEffect, useState} from 'react';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Grid} from '@astryxdesign/core/Grid';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {MultiSelector} from '@astryxdesign/core/MultiSelector';
import {NumberInput} from '@astryxdesign/core/NumberInput';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Heading, Text} from '@astryxdesign/core/Text';
import {useToast} from '@astryxdesign/core/Toast';
import {ErrorState} from '../../app/states';
import {errorMessage, num, request} from '../../lib/api';
import {weightsTotal} from '../crm';

type Scoring = {weights: Record<string, number>; priority_groups: string[]; groups: string[]; scored: number; total: number};
const AREA: Record<string, {label: string; hint: string}> = {
  fit: {label: 'Fit', hint: 'Industry and priority group'},
  size: {label: 'Size', hint: 'Vehicles, drivers and employees'},
  contact: {label: 'Contact', hint: 'Named person, email and phone'},
  web: {label: 'Web presence', hint: 'A checked website'},
  engagement: {label: 'Engagement', hint: 'Status, notes and communications in the CRM'},
};

export default function ScoringPage() {
  const showToast = useToast();
  const [data, setData] = useState<Scoring | null>(null);
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [groups, setGroups] = useState<string[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState<'save' | 'run' | null>(null);

  const load = useCallback(() => {
    setError(null);
    request<Scoring>('/api/scoring').then(d => { setData(d); setWeights(d.weights); setGroups(d.priority_groups); }).catch(setError);
  }, []);
  useEffect(load, [load]);

  const total = weightsTotal(weights);
  const save = async () => {
    setBusy('save');
    try {
      await request('/api/scoring', {method: 'PATCH', body: {weights, priority_groups: groups}});
      showToast({body: 'Scoring settings saved. Run scoring to apply them.'});
      load();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };
  const run = async () => {
    setBusy('run');
    try {
      const r = await request<{scored: number}>('/api/scoring/run', {method: 'POST'});
      showToast({body: `CRM scores updated for ${num(r.scored)} leads.`});
      load();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };

  if (error) return <ErrorState error={error} title="Could not load scoring" onRetry={load} />;
  if (!data) return <Spinner label="Loading scoring" />;

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Scoring</Heading>
        <Text type="supporting">Weights for the CRM score. The original imported score never changes; the CRM score is kept beside it.</Text>
      </VStack>
      <Card padding={4}>
        <VStack gap={4}>
          <Heading level={2}>Weights</Heading>
          <Grid columns={{minWidth: 200, max: 3}} gap={4}>
            {Object.keys(weights).map(k => (
              <NumberInput key={k} label={AREA[k]?.label ?? k} description={AREA[k]?.hint} min={0} max={100} value={weights[k]}
                onChange={(v: number | null) => setWeights(w => ({...w, [k]: Math.round(v ?? 0)}))} />
            ))}
          </Grid>
          <ProgressBar label="Total of all weights" hasValueLabel value={Math.min(total, 100)} max={100}
            formatValueLabel={() => `${total} / 100`} variant={total === 100 ? 'success' : 'warning'} />
          {total !== 100 && <Banner status="warning" title={`Weights add up to ${total}. They must total exactly 100.`} collapsible={false} />}
          <MultiSelector label="Priority industry groups" description="Leads in these groups get more Fit points." value={groups} onChange={setGroups}
            options={data.groups.map(g => ({value: g, label: g}))} triggerDisplay="labels" hasClear />
          <HStack gap={3} wrap="wrap">
            <Button label="Save settings" variant="primary" isDisabled={total !== 100} isLoading={busy === 'save'} onClick={() => void save()} />
          </HStack>
        </VStack>
      </Card>
      <Card padding={4}>
        <VStack gap={3}>
          <Heading level={2}>CRM scores</Heading>
          <ProgressBar label="Leads with a CRM score" hasValueLabel value={data.scored} max={Math.max(1, data.total)}
            formatValueLabel={() => `${num(data.scored)} of ${num(data.total)} scored`} />
          <Text type="supporting">Running scoring recalculates the CRM score for every lead with the saved settings.</Text>
          <HStack><Button label="Run scoring now" variant="secondary" isLoading={busy === 'run'} onClick={() => void run()} /></HStack>
        </VStack>
      </Card>
    </VStack>
  );
}
