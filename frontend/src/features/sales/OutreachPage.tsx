import {useCallback, useEffect, useState} from 'react';
import {useSearchParams} from 'react-router';
import {Banner} from '@astryxdesign/core/Banner';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {VStack} from '@astryxdesign/core/Layout';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Heading, Text} from '@astryxdesign/core/Text';
import {ErrorState} from '../../app/states';
import {request} from '../../lib/api';
import type {Draft} from '../crm';
import {DraftCard} from '../crmParts';

const FILTERS = [
  {value: 'all', label: 'All'},
  {value: 'draft', label: 'Drafts'},
  {value: 'approved', label: 'Approved'},
  {value: 'sent_manually', label: 'Sent'},
];

export default function OutreachPage() {
  const [sp, setSp] = useSearchParams();
  const status = FILTERS.some(f => f.value === sp.get('status')) ? sp.get('status')! : 'all';
  const [drafts, setDrafts] = useState<Draft[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    setError(null);
    request<{items: Draft[]}>(`/api/drafts${status === 'all' ? '' : `?status=${status}`}`).then(r => setDrafts(r.items)).catch(setError);
  }, [status]);
  useEffect(load, [load]);

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Email & outreach</Heading>
        <Text type="supporting">Drafts written for your leads. The CRM never sends email: approve a draft, then send it yourself from your own mail app.</Text>
      </VStack>
      <Banner status="info" title="Nothing here is sent automatically" description="Create drafts from a lead's Emails tab or the AI command center. After you send one yourself, mark it as sent so the team knows." collapsible={false} />
      <SegmentedControl label="Draft status" value={status} onChange={v => setSp(v === 'all' ? {} : {status: v}, {replace: true})}>
        {FILTERS.map(f => <SegmentedControlItem key={f.value} value={f.value} label={f.label} />)}
      </SegmentedControl>
      {error ? <ErrorState error={error} title="Could not load drafts" onRetry={load} />
        : !drafts ? <Spinner label="Loading drafts" />
        : drafts.length === 0 ? <EmptyState title="No drafts here" description="Open a lead and use its Emails tab to write one." />
        : <VStack gap={2}>{drafts.map(d => <DraftCard key={`${d.id}-${d.updated_at}`} draft={d} onChanged={load} showLead />)}</VStack>}
    </VStack>
  );
}
