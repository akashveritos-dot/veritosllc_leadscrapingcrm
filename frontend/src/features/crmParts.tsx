import {useState, type FormEvent} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {DateTimeInput, type ISODateTimeString} from '@astryxdesign/core/DateTimeInput';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {useClipboard} from '@astryxdesign/core/hooks';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {Section} from '@astryxdesign/core/Section';
import {Selector} from '@astryxdesign/core/Selector';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {CheckCircleIcon, ClipboardDocumentIcon, EnvelopeIcon} from '@heroicons/react/24/outline';
import {useAuth} from '../app/auth';
import {errorMessage, formatTime, request} from '../lib/api';
import {
  DRAFT_STATUS, DUE, LEAD_STATUS_VARIANT, STRENGTH_VARIANT, TASK_KIND_LABEL, defaultDue, dueState, hasPlaceholder, localToIso, mailtoHref,
  type Draft, type Task, type TaskKind,
} from './crm';
import {STATUS_LABEL} from './leads/leadQuery';

const DOT = {success: 'success', info: 'accent', warning: 'warning', error: 'error', neutral: 'neutral'} as const;

/** Status as a coloured dot plus its words, so colour is never the only signal (Astryx: Badge is for rare attention items). */
export const StatusText = ({label, variant}: {label: string; variant: keyof typeof DOT}) => (
  <HStack gap={2} vAlign="center"><StatusDot variant={DOT[variant]} label={label} /><Text>{label}</Text></HStack>
);
export const StrengthBadge = ({strength, score}: {strength: string; score?: number}) => (
  <StatusText label={score == null ? strength : `${score} · ${strength}`} variant={STRENGTH_VARIANT[strength] ?? 'neutral'} />
);
export const LeadStatusBadge = ({status}: {status: string}) => (
  <StatusText label={STATUS_LABEL[status] ?? status} variant={LEAD_STATUS_VARIANT[status] ?? 'neutral'} />
);
/** Overdue is the one state that needs attention, so it alone is a solid Badge. */
export const DueBadge = ({task}: {task: Pick<Task, 'due_at' | 'done_at'>}) => {
  const state = dueState(task);
  const d = DUE[state];
  return state === 'overdue' ? <Badge label={d.label} variant="error" /> : <StatusText label={d.label} variant={d.variant} />;
};

/** Create a task on one lead. */
export function TaskDialog({leadId, company, isOpen, onClose, onSaved, initial}: {
  leadId: number; company: string; isOpen: boolean; onClose: () => void; onSaved: () => void; initial?: {title?: string; kind?: TaskKind};
}) {
  const showToast = useToast();
  const [title, setTitle] = useState(initial?.title ?? '');
  const [kind, setKind] = useState<TaskKind>(initial?.kind ?? 'follow_up');
  const [due, setDue] = useState<ISODateTimeString | undefined>(defaultDue() as ISODateTimeString);
  const [error, setError] = useState('');
  const [tried, setTried] = useState(false);
  const [saving, setSaving] = useState(false);
  const close = () => { setTitle(initial?.title ?? ''); setKind(initial?.kind ?? 'follow_up'); setDue(defaultDue() as ISODateTimeString); setError(''); setTried(false); onClose(); };
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!title.trim() || !due) return;
    setSaving(true);
    setError('');
    try {
      await request('/api/tasks', {method: 'POST', body: {lead_id: leadId, title: title.trim(), kind, due_at: localToIso(due)}});
      showToast({body: 'Task added.'});
      close();
      onSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };
  return (
    <Dialog isOpen={isOpen} onOpenChange={o => !o && close()} purpose="form" width={480}>
      <form onSubmit={submit} noValidate>
        <VStack gap={4} padding={6}>
          <DialogHeader title="New task" subtitle={company} onOpenChange={o => !o && close()} />
          {error && <Banner status="error" title={error} collapsible={false} />}
          <TextInput label="What needs doing" value={title} onChange={setTitle} isRequired placeholder="e.g. Call back about fleet size"
            status={tried && !title.trim() ? {type: 'error', message: 'Describe the task.'} : undefined} />
          <Selector label="Kind" value={kind} onChange={v => v && setKind(v as TaskKind)}
            options={Object.entries(TASK_KIND_LABEL).map(([value, label]) => ({value, label}))} />
          <DateTimeInput label="Due" value={due} onChange={setDue} isRequired timeOptionInterval={15}
            status={tried && !due ? {type: 'error', message: 'Pick a due date and time.'} : undefined} />
          <HStack gap={3} hAlign="end">
            <Button label="Cancel" variant="secondary" onClick={close} />
            <Button label="Add task" type="submit" variant="primary" isLoading={saving} />
          </HStack>
        </VStack>
      </form>
    </Dialog>
  );
}

/** Tasks as rows with due state, lead link and a done toggle. */
export function TaskList({tasks, onChanged, showLead = true, empty = 'No tasks.'}: {tasks: Task[]; onChanged: () => void; showLead?: boolean; empty?: string}) {
  const showToast = useToast();
  const [busy, setBusy] = useState<number | null>(null);
  const toggle = async (t: Task) => {
    setBusy(t.id);
    try {
      await request(`/api/tasks/${t.id}`, {method: 'PATCH', body: {done: !t.done_at}});
      showToast({body: t.done_at ? 'Task reopened.' : 'Task done.'});
      onChanged();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };
  if (!tasks.length) return <Text type="supporting">{empty}</Text>;
  return (
    <List hasDividers>
      {tasks.map(t => (
        <ListItem
          key={t.id} itemKey={t.id} align="start"
          label={<Text weight="bold">{t.title}</Text>}
          description={
            <VStack gap={1}>
              <HStack gap={2} wrap="wrap" vAlign="center">
                <DueBadge task={t} />
                <Text type="supporting">{TASK_KIND_LABEL[t.kind] ?? t.kind} · due {formatTime(t.due_at, true)}</Text>
              </HStack>
              <Text type="supporting">
                {showLead && <><Link href={`/leads/${t.lead.id}?tab=activity`}>{t.lead.company}</Link> · </>}
                {t.assigned_to ? `For ${t.assigned_to.name}` : 'Unassigned'}
              </Text>
            </VStack>
          }
          endContent={
            <Button label={t.done_at ? `Reopen ${t.title}` : `Mark ${t.title} done`} variant="secondary" size="sm" isLoading={busy === t.id}
              icon={<Icon icon={CheckCircleIcon} size="sm" />} onClick={() => void toggle(t)}>{t.done_at ? 'Reopen' : 'Done'}</Button>
          }
        />
      ))}
    </List>
  );
}

/**
 * One email draft. People edit, approve, copy or open it in their own mail app; the CRM never sends email.
 * Editing returns an approved draft to "draft" (the server decides).
 */
export function DraftCard({draft, onChanged, showLead = false}: {draft: Draft; onChanged: () => void; showLead?: boolean}) {
  const {can} = useAuth();
  const showToast = useToast();
  const {copy} = useClipboard({announce: 'Copied'});
  const [editing, setEditing] = useState(false);
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [to, setTo] = useState(draft.to_email ?? '');
  const [busy, setBusy] = useState<string | null>(null);
  const s = DRAFT_STATUS[draft.status];

  const act = async (name: string, path: string, method: 'POST' | 'PATCH', payload: unknown, done: string) => {
    setBusy(name);
    try {
      await request(path, {method, body: payload});
      showToast({body: done});
      setEditing(false);
      onChanged();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };

  return (
    <Section variant="section" padding={4} dividers={['top']}>
      <VStack gap={3}>
        <HStack gap={2} vAlign="center" wrap="wrap">
          <StackItem size="fill">
            <VStack gap={0.5}>
              <Text weight="bold">{draft.subject}</Text>
              <Text type="supporting">
                {showLead && <><Link href={`/leads/${draft.lead.id}?tab=emails`}>{draft.lead.company}</Link> · </>}
                To {draft.to_email ?? 'no address'} · {draft.mode.replace(/_/g, ' ')} · {draft.generated_by === 'ai' ? 'AI draft' : 'Template'} · {formatTime(draft.updated_at ?? draft.created_at, true)}
              </Text>
            </VStack>
          </StackItem>
          <Badge label={s.label} variant={s.variant} />
        </HStack>
        {hasPlaceholder(draft.body) && <Banner status="warning" title="Contains the [Your Name] placeholder" description="Set your sender details in Settings, or edit the text, before approving." collapsible={false} />}
        {editing ? (
          <VStack gap={3}>
            <TextInput label="To" type="email" value={to} onChange={setTo} />
            <TextInput label="Subject" value={subject} onChange={setSubject} />
            <TextArea label="Body" value={body} onChange={setBody} rows={10} />
          </VStack>
        ) : (
          <VStack gap={1}>{draft.body.split(/\r?\n/).map((l, i) => <Text key={i}>{l || '\u00a0'}</Text>)}</VStack>
        )}
        {draft.facts.length > 0 && !editing && (
          <Text type="supporting">Based on: {draft.facts.join(' · ')}</Text>
        )}
        <HStack gap={2} wrap="wrap">
          {editing ? (
            <>
              <Button label="Save changes" variant="primary" size="sm" isLoading={busy === 'save'}
                onClick={() => void act('save', `/api/drafts/${draft.id}`, 'PATCH', {subject, body, to_email: to || null}, 'Draft saved.')} />
              <Button label="Cancel" variant="secondary" size="sm" onClick={() => { setEditing(false); setSubject(draft.subject); setBody(draft.body); setTo(draft.to_email ?? ''); }} />
            </>
          ) : (
            <>
              {draft.status !== 'sent_manually' && <Button label="Edit" variant="secondary" size="sm" onClick={() => setEditing(true)} />}
              {draft.status === 'draft' && can('emails.approve_send') && (
                <Button label="Approve" variant="primary" size="sm" isLoading={busy === 'approve'}
                  onClick={() => void act('approve', `/api/drafts/${draft.id}/approve`, 'POST', undefined, 'Draft approved. It is not sent: send it from your own mail app.')} />
              )}
              <Button label="Copy text" variant="secondary" size="sm" icon={<Icon icon={ClipboardDocumentIcon} size="sm" />}
                onClick={() => void copy(`Subject: ${draft.subject}\n\n${draft.body}`).then(ok => showToast({body: ok ? 'Copied to clipboard.' : 'Could not copy.', type: ok ? 'info' : 'error'}))} />
              {draft.status === 'approved' && (
                <>
                  <Button label="Open in my mail app" variant="secondary" size="sm" icon={<Icon icon={EnvelopeIcon} size="sm" />} href={mailtoHref(draft.to_email, draft.subject, draft.body)} />
                  <Button label="I sent it" variant="secondary" size="sm" isLoading={busy === 'sent'}
                    onClick={() => void act('sent', `/api/drafts/${draft.id}/mark-sent`, 'POST', undefined, 'Recorded as sent by you.')} />
                </>
              )}
            </>
          )}
        </HStack>
      </VStack>
    </Section>
  );
}
