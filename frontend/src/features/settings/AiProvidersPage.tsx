import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {List, ListItem} from '@astryxdesign/core/List';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Switch} from '@astryxdesign/core/Switch';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {PlusIcon} from '@heroicons/react/24/outline';
import {ErrorState} from '../../app/states';
import {errorMessage, request} from '../../lib/api';

type Kind = 'anthropic' | 'openai' | 'openai_compatible' | 'gemini';
type Provider = {id: number; kind: Kind; label: string; model: string; base_url: string | null; key_hint: string | null; is_default: boolean};
const KIND_LABEL: Record<Kind, string> = {anthropic: 'Anthropic', openai: 'OpenAI', openai_compatible: 'OpenAI-compatible (custom URL)', gemini: 'Google Gemini'};

/** Add or edit a provider. The key is write-only: leave it blank when editing to keep the stored one. */
function ProviderDialog({editing, isOpen, onClose, onSaved}: {editing: Provider | null; isOpen: boolean; onClose: () => void; onSaved: () => void}) {
  const [kind, setKind] = useState<Kind>(editing?.kind ?? 'anthropic');
  const [label, setLabel] = useState(editing?.label ?? '');
  const [model, setModel] = useState(editing?.model ?? '');
  const [baseUrl, setBaseUrl] = useState(editing?.base_url ?? '');
  const [apiKey, setApiKey] = useState('');
  const [isDefault, setIsDefault] = useState(editing?.is_default ?? false);
  const [tried, setTried] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const needsUrl = kind === 'openai_compatible';

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!label.trim() || !model.trim() || (!editing && !apiKey) || (needsUrl && !baseUrl.trim())) return;
    setSaving(true);
    setError('');
    const body: Record<string, unknown> = {kind, label: label.trim(), model: model.trim(), base_url: needsUrl ? baseUrl.trim() : null, is_default: isDefault};
    if (apiKey) body.api_key = apiKey;
    try {
      await request(editing ? `/api/ai/providers/${editing.id}` : '/api/ai/providers', {method: editing ? 'PATCH' : 'POST', body});
      setApiKey('');
      onSaved();
      onClose();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const err = (bad: boolean, message: string) => (tried && bad ? {type: 'error' as const, message} : undefined);
  return (
    <Dialog isOpen={isOpen} onOpenChange={o => !o && onClose()} purpose="form" width={520}>
      <form onSubmit={submit} noValidate>
        <VStack gap={4} padding={6}>
          <DialogHeader title={editing ? `Edit ${editing.label}` : 'Add AI provider'} subtitle="Keys are stored on the server and never shown again." onOpenChange={o => !o && onClose()} />
          {error && <Banner status="error" title={error} collapsible={false} />}
          <Selector label="Provider" value={kind} onChange={v => v && setKind(v as Kind)} options={Object.entries(KIND_LABEL).map(([value, l]) => ({value, label: l}))} />
          <TextInput label="Name" value={label} onChange={setLabel} isRequired placeholder="e.g. Team Claude" status={err(!label.trim(), 'Give it a name.')} />
          <TextInput label="Model" value={model} onChange={setModel} isRequired placeholder="Model id from the provider" status={err(!model.trim(), 'Enter the model id.')} />
          {needsUrl && <TextInput label="Base URL" type="url" value={baseUrl} onChange={setBaseUrl} isRequired placeholder="https://…" status={err(!baseUrl.trim(), 'Enter the API base URL.')} />}
          <TextInput label="API key" type="password" autoComplete="off" value={apiKey} onChange={setApiKey} isRequired={!editing}
            description={editing ? `Leave blank to keep the current key (${editing.key_hint ?? 'hidden'}).` : 'Write-only: it is never shown again after saving.'}
            status={err(!editing && !apiKey, 'Paste the API key.')} />
          <Switch label="Use as the default provider" value={isDefault} onChange={setIsDefault} />
          <HStack gap={3} hAlign="end">
            <Button label="Cancel" variant="secondary" onClick={onClose} />
            <Button label={editing ? 'Save' : 'Add provider'} type="submit" variant="primary" isLoading={saving} />
          </HStack>
        </VStack>
      </form>
    </Dialog>
  );
}

export default function AiProvidersPage() {
  const showToast = useToast();
  const [providers, setProviders] = useState<Provider[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [dialog, setDialog] = useState<{editing: Provider | null} | null>(null);
  const [deleting, setDeleting] = useState<Provider | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    request<Provider[]>('/api/ai/providers').then(setProviders).catch(setError);
  }, []);
  useEffect(load, [load]);

  const test = async (p: Provider) => {
    setBusy(`test-${p.id}`);
    try {
      const r = await request<{ok: boolean; error?: string}>(`/api/ai/providers/${p.id}/test`, {method: 'POST'});
      showToast(r.ok ? {body: `${p.label} answered. It works.`} : {body: `${p.label} failed: ${r.error ?? 'no answer'}`, type: 'error'});
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };
  const makeDefault = async (p: Provider) => {
    setBusy(`default-${p.id}`);
    try {
      await request(`/api/ai/providers/${p.id}`, {method: 'PATCH', body: {is_default: true}});
      showToast({body: `${p.label} is now the default.`});
      load();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };
  const remove = async () => {
    if (!deleting) return;
    const p = deleting;
    try {
      await request(`/api/ai/providers/${p.id}`, {method: 'DELETE'});
      showToast({body: `${p.label} removed.`});
      load();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setDeleting(null);
    }
  };

  if (error) return <ErrorState error={error} title="Could not load AI providers" onRetry={load} />;
  if (!providers) return <Spinner label="Loading AI providers" />;

  return (
    <VStack gap={6}>
      <HStack gap={3} wrap="wrap" vAlign="center">
        <StackItem size="fill">
          <VStack gap={1}>
            <Heading level={1}>AI providers</Heading>
            <Text type="supporting">Connect a model for the command center, website research and email drafts. Without one, the CRM runs in built-in mode.</Text>
          </VStack>
        </StackItem>
        <Button label="Add provider" variant="primary" icon={<Icon icon={PlusIcon} />} onClick={() => setDialog({editing: null})} />
      </HStack>
      {providers.length === 0 ? (
        <EmptyState title="No AI provider yet" description="The command center works in built-in mode until you add one." actions={<Button label="Add provider" variant="primary" onClick={() => setDialog({editing: null})} />} />
      ) : (
        <List hasDividers>
          {providers.map(p => (
            <ListItem key={p.id} itemKey={p.id} align="start"
              label={<HStack gap={2} vAlign="center"><Text weight="bold">{p.label}</Text>{p.is_default && <Badge label="Default" variant="success" />}</HStack>}
              description={<Text type="supporting">{KIND_LABEL[p.kind] ?? p.kind} · {p.model}{p.base_url ? ` · ${p.base_url}` : ''} · key {p.key_hint ?? 'hidden'}</Text>}
              endContent={
                <HStack gap={2} wrap="wrap">
                  <Button label={`Test ${p.label}`} variant="secondary" size="sm" isLoading={busy === `test-${p.id}`} onClick={() => void test(p)}>Test</Button>
                  {!p.is_default && <Button label={`Make ${p.label} the default`} variant="ghost" size="sm" isLoading={busy === `default-${p.id}`} onClick={() => void makeDefault(p)}>Make default</Button>}
                  <Button label={`Edit ${p.label}`} variant="ghost" size="sm" onClick={() => setDialog({editing: p})}>Edit</Button>
                  <Button label={`Delete ${p.label}`} variant="ghost" size="sm" onClick={() => setDeleting(p)}>Delete</Button>
                </HStack>
              } />
          ))}
        </List>
      )}
      {dialog && <ProviderDialog key={dialog.editing?.id ?? 'new'} editing={dialog.editing} isOpen onClose={() => setDialog(null)} onSaved={load} />}
      <AlertDialog
        isOpen={deleting !== null} onOpenChange={o => !o && setDeleting(null)}
        title={`Delete ${deleting?.label ?? 'provider'}?`}
        description="Its stored key is deleted. Features that used it fall back to the default provider or to built-in mode."
        actionLabel="Delete" onAction={() => void remove()}
      />
    </VStack>
  );
}
