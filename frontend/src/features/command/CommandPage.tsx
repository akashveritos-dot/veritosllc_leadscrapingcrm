import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Grid} from '@astryxdesign/core/Grid';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {useToast} from '@astryxdesign/core/Toast';
import {PaperAirplaneIcon, SparklesIcon} from '@heroicons/react/24/outline';
import {useAuth} from '../../app/auth';
import {ErrorState} from '../../app/states';
import {errorMessage, formatTime, request} from '../../lib/api';
import type {LeadRef} from '../crm';

type Proposal = {index: number; kind: 'create_task' | 'set_status' | 'add_note' | 'draft_email'; lead: LeadRef; summary: string; data: Record<string, unknown>; applied: boolean};
type Run = {
  id: number; prompt: string; status: 'done' | 'failed'; mode: 'ai' | 'built_in'; answer: string;
  steps: {tool: string; input: Record<string, unknown>; summary: string}[];
  leads: {id: number; company: string; score: number; city: string; industry: string}[];
  proposals: Proposal[]; created_at: string;
};
type Status = {configured: boolean; provider: {label: string; model: string; kind: string} | null};

const EXAMPLES = [
  'Show the 10 strongest healthcare leads in Miami',
  'Which leads have an email and no status yet?',
  'Create follow-up tasks for qualified leads due Friday',
  'Draft a friendly first email for the top 5 construction leads',
];
const PROPOSAL_LABEL: Record<Proposal['kind'], string> = {create_task: 'Create task', set_status: 'Change status', add_note: 'Add note', draft_email: 'Draft email'};

function RunResult({run, onApplied}: {run: Run; onApplied: (r: Run) => void}) {
  const showToast = useToast();
  const [busy, setBusy] = useState<number | null>(null);
  const apply = async (p: Proposal) => {
    setBusy(p.index);
    try {
      onApplied(await request<Run>(`/api/agent/runs/${run.id}/apply`, {method: 'POST', body: {index: p.index}}));
      showToast({body: `Applied: ${p.summary}`});
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };
  return (
    <VStack gap={4}>
      <HStack gap={2} wrap="wrap" vAlign="center">
        <StackItem size="fill"><Text type="supporting">You asked: {run.prompt}</Text></StackItem>
        <Badge label={run.mode === 'ai' ? 'AI' : 'Built-in mode'} variant={run.mode === 'ai' ? 'purple' : 'neutral'} />
        {run.status === 'failed' && <Badge label="Failed" variant="error" />}
      </HStack>
      {run.answer && <VStack gap={1}>{run.answer.split(/\r?\n/).map((l, i) => <Text key={i}>{l || '\u00a0'}</Text>)}</VStack>}

      {run.proposals.length > 0 && (
        <VStack gap={2}>
          <Heading level={3}>Proposed changes</Heading>
          <Text type="supporting">Nothing changes until you apply it.</Text>
          <Grid columns={{minWidth: 260, max: 2}} gap={3}>
            {run.proposals.map(p => (
              <Card key={p.index} padding={4}>
                <VStack gap={2}>
                  <HStack gap={2} vAlign="center">
                    <StackItem size="fill"><Text weight="bold">{PROPOSAL_LABEL[p.kind] ?? p.kind}</Text></StackItem>
                    {p.applied && <Badge label="Applied" variant="success" />}
                  </HStack>
                  <Link href={`/leads/${p.lead.id}`}>{p.lead.company}</Link>
                  <Text type="supporting">{p.summary}</Text>
                  <HStack>
                    <Button label={p.applied ? 'Applied' : 'Apply'} variant={p.applied ? 'secondary' : 'primary'} size="sm"
                      isDisabled={p.applied} isLoading={busy === p.index} onClick={() => void apply(p)} />
                  </HStack>
                </VStack>
              </Card>
            ))}
          </Grid>
        </VStack>
      )}

      {run.leads.length > 0 && (
        <VStack gap={2}>
          <Heading level={3}>Leads found ({run.leads.length})</Heading>
          <List hasDividers>
            {run.leads.map(l => (
              <ListItem key={l.id} itemKey={l.id} href={`/leads/${l.id}`} label={<Text weight="bold">{l.company}</Text>}
                description={<Text type="supporting">Score {l.score} · {l.city} · {l.industry}</Text>} />
            ))}
          </List>
        </VStack>
      )}

      {run.steps.length > 0 && (
        <VStack gap={2}>
          <Heading level={3}>Steps taken</Heading>
          <List hasDividers listStyle="decimal">
            {run.steps.map((s, i) => (
              <ListItem key={i} itemKey={i} label={<Text>{s.summary}</Text>} description={<Text type="supporting">{s.tool}</Text>} />
            ))}
          </List>
        </VStack>
      )}
    </VStack>
  );
}

export default function CommandPage() {
  const {can} = useAuth();
  const [status, setStatus] = useState<Status | null>(null);
  const [history, setHistory] = useState<Run[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [prompt, setPrompt] = useState('');
  const [current, setCurrent] = useState<Run | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [runError, setRunError] = useState('');

  const load = useCallback(() => {
    setError(null);
    Promise.all([request<Status>('/api/ai/status'), request<Run[]>('/api/agent/runs')])
      .then(([s, h]) => { setStatus(s); setHistory(h); })
      .catch(setError);
  }, []);
  useEffect(load, [load]);

  const run = async (e?: FormEvent) => {
    e?.preventDefault();
    const text = prompt.trim();
    if (!text) { setRunError('Type what you want to find or do.'); return; }
    setIsRunning(true);
    setRunError('');
    try {
      const r = await request<Run>('/api/agent/runs', {method: 'POST', body: {prompt: text}});
      setCurrent(r);
      setHistory(h => [r, ...(h ?? []).filter(x => x.id !== r.id)].slice(0, 30));
    } catch (err) {
      setRunError(errorMessage(err));
    } finally {
      setIsRunning(false);
    }
  };

  const replace = (r: Run) => { setCurrent(r); setHistory(h => (h ?? []).map(x => (x.id === r.id ? r : x))); };

  if (error) return <ErrorState error={error} title="Could not load the command center" onRetry={load} />;
  if (!status || !history) return <Spinner label="Loading command center" />;

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>AI command center</Heading>
        <Text type="supporting">Ask in plain words. It searches your leads and proposes changes; you decide what to apply.</Text>
      </VStack>

      {status.configured ? (
        <Banner status="info" title={`Using ${status.provider?.label} (${status.provider?.model})`} collapsible={false} />
      ) : (
        <Banner
          status="warning" collapsible={false}
          title="Built-in mode: no AI provider is set up"
          description="Simple commands such as searching and filtering still work. Connect an AI provider for open questions and email drafts."
          endContent={can('settings.manage') ? <Button label="Set up AI providers" variant="secondary" size="sm" href="/settings/ai" /> : undefined}
        />
      )}

      <Card padding={4}>
        <form onSubmit={run} noValidate>
          <VStack gap={3}>
            <TextArea label="What do you want to do?" value={prompt} onChange={setPrompt} rows={3} maxLength={2000}
              placeholder="e.g. Show strong trucking leads in Tampa without a status" status={runError ? {type: 'error', message: runError} : undefined} />
            <HStack gap={2} wrap="wrap" vAlign="center">
              <StackItem size="fill">
                <HStack gap={2} wrap="wrap">
                  {EXAMPLES.map(x => <Button key={x} label={x} variant="ghost" size="sm" onClick={() => setPrompt(x)} />)}
                </HStack>
              </StackItem>
              <Button label="Run" type="submit" variant="primary" icon={<Icon icon={PaperAirplaneIcon} />} isLoading={isRunning} />
            </HStack>
          </VStack>
        </form>
      </Card>

      {isRunning && <Spinner label="Working on it" />}
      {current && !isRunning && <Card padding={4}><RunResult run={current} onApplied={replace} /></Card>}

      <VStack gap={2}>
        <Heading level={2}>History</Heading>
        {history.length === 0 ? (
          <Text type="supporting">Your last 30 requests appear here.</Text>
        ) : (
          <List hasDividers>
            {history.map(h => (
              <ListItem key={h.id} itemKey={h.id} isSelected={current?.id === h.id} onClick={() => setCurrent(h)}
                startContent={<Icon icon={SparklesIcon} size="sm" />}
                label={<Text maxLines={1}>{h.prompt}</Text>}
                description={<Text type="supporting">{formatTime(h.created_at, true)} · {h.mode === 'ai' ? 'AI' : 'Built-in'} · {h.leads.length} leads · {h.proposals.filter(p => !p.applied).length} open proposals</Text>} />
            ))}
          </List>
        )}
      </VStack>
    </VStack>
  );
}
