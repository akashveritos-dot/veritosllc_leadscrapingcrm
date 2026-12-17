import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {VStack} from '@astryxdesign/core/Layout';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextArea} from '@astryxdesign/core/TextArea';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {ErrorState} from '../../app/states';
import {errorMessage, request} from '../../lib/api';

type Sender = {name: string; title: string; company: string; phone: string; signature: string};
const EMPTY: Sender = {name: '', title: '', company: '', phone: '', signature: ''};

export default function SenderPage() {
  const showToast = useToast();
  const [form, setForm] = useState<Sender | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [saving, setSaving] = useState(false);
  const [tried, setTried] = useState(false);

  const load = useCallback(() => {
    setError(null);
    request<Partial<Record<keyof Sender, string | null>>>('/api/sender')
      .then(s => setForm(Object.fromEntries(Object.keys(EMPTY).map(k => [k, s?.[k as keyof Sender] ?? ''])) as Sender))
      .catch(setError);
  }, []);
  useEffect(load, [load]);

  const field = (k: keyof Sender) => ({value: form?.[k] ?? '', onChange: (v: string) => setForm(f => f && {...f, [k]: v})});
  const save = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!form?.name.trim()) return;
    setSaving(true);
    try {
      await request('/api/sender', {method: 'PATCH', body: form});
      showToast({body: 'Sender details saved. New drafts use them instead of [Your Name].'});
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setSaving(false);
    }
  };

  if (error) return <ErrorState error={error} title="Could not load sender details" onRetry={load} />;
  if (!form) return <Spinner label="Loading sender details" />;

  return (
    <VStack gap={6} maxWidth={640}>
      <VStack gap={1}>
        <Heading level={1}>Sender</Heading>
        <Text type="supporting">Who the email drafts are from. Drafts cannot be approved while they still say [Your Name].</Text>
      </VStack>
      {!form.name && <Banner status="warning" title="No sender set yet" description="Drafts keep the [Your Name] placeholder until you fill this in." collapsible={false} />}
      <Card padding={4}>
        <form onSubmit={save} noValidate>
          <VStack gap={4}>
            <TextInput label="Name" {...field('name')} isRequired status={tried && !form.name.trim() ? {type: 'error', message: 'Enter the sender name.'} : undefined} />
            <TextInput label="Job title" {...field('title')} isOptional />
            <TextInput label="Company" {...field('company')} isOptional />
            <TextInput label="Phone" type="tel" {...field('phone')} isOptional />
            <TextArea label="Signature" {...field('signature')} rows={4} isOptional description="Added to the end of new drafts." />
            <VStack hAlign="start"><Button label="Save sender" type="submit" variant="primary" isLoading={saving} /></VStack>
          </VStack>
        </form>
      </Card>
    </VStack>
  );
}
