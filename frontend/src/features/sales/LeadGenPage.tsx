import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {Badge} from '@astryxdesign/core/Badge';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {Link} from '@astryxdesign/core/Link';
import {List, ListItem} from '@astryxdesign/core/List';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {Heading, Text} from '@astryxdesign/core/Text';
import {useToast} from '@astryxdesign/core/Toast';
import {ErrorState} from '../../app/states';
import {errorMessage, formatTime, num, request} from '../../lib/api';
import type {LeadRef} from '../crm';

type Option = {value: string; label: string};
type Prospect = {
  id: number; name: string; category: string; city: string; phone: string | null; email: string | null; website: string | null;
  address: string | null; source_url: string | null; status: 'new' | 'accepted' | 'dismissed'; duplicate_of: LeadRef | null; found_at: string;
};
type SearchResult = {found: number; new: number; duplicates: number; items: Prospect[]};

/** Cities may come as plain strings or as options; accept both. */
const asOptions = (xs: (string | Option)[]) => xs.map(x => (typeof x === 'string' ? {value: x, label: x} : x));

const External = ({href, children}: {href: string; children: string}) => <Link href={href} target="_blank" rel="noopener noreferrer">{children}</Link>;

export default function LeadGenPage() {
  const showToast = useToast();
  const [options, setOptions] = useState<{categories: Option[]; cities: Option[]} | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [category, setCategory] = useState<string | null>(null);
  const [city, setCity] = useState<string | null>(null);
  const [isSearching, setIsSearching] = useState(false);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [searchError, setSearchError] = useState('');
  const [tab, setTab] = useState<'new' | 'accepted' | 'dismissed'>('new');
  const [items, setItems] = useState<Prospect[] | null>(null);
  const [listError, setListError] = useState<unknown>(null);
  const [busy, setBusy] = useState<number | null>(null);

  useEffect(() => {
    request<{categories: (string | Option)[]; cities: (string | Option)[]}>('/api/prospects/options')
      .then(o => setOptions({categories: asOptions(o.categories), cities: asOptions(o.cities)}))
      .catch(setError);
  }, []);
  const loadList = useCallback(() => {
    setListError(null);
    request<{items: Prospect[]}>(`/api/prospects?status=${tab}`).then(r => setItems(r.items)).catch(setListError);
  }, [tab]);
  useEffect(loadList, [loadList]);

  const search = async (e: FormEvent) => {
    e.preventDefault();
    if (!category || !city) { setSearchError('Choose a category and a city.'); return; }
    setIsSearching(true);
    setSearchError('');
    setResult(null);
    try {
      setResult(await request<SearchResult>('/api/prospects/search', {method: 'POST', body: {category, city}}));
      if (tab === 'new') loadList(); else setTab('new');
    } catch (err) {
      setSearchError(errorMessage(err));
    } finally {
      setIsSearching(false);
    }
  };

  const setStatus = async (p: Prospect, status: Prospect['status']) => {
    setBusy(p.id);
    try {
      await request(`/api/prospects/${p.id}`, {method: 'PATCH', body: {status}});
      showToast({body: `${p.name}: ${status === 'accepted' ? 'accepted' : status === 'dismissed' ? 'dismissed' : 'moved back to new'}.`});
      loadList();
    } catch (err) {
      showToast({body: errorMessage(err), type: 'error'});
    } finally {
      setBusy(null);
    }
  };

  if (error) return <ErrorState error={error} title="Could not load lead generation" />;
  if (!options) return <Spinner label="Loading lead generation" />;

  return (
    <VStack gap={6}>
      <VStack gap={1}>
        <Heading level={1}>Lead generation</Heading>
        <Text type="supporting">Find new businesses in public OpenStreetMap data. Results are unscored and unverified until you review them.</Text>
      </VStack>

      <Card padding={4}>
        <form onSubmit={search} noValidate>
          <VStack gap={3}>
            {searchError && <Banner status="error" title={searchError} collapsible={false} />}
            <HStack gap={3} wrap="wrap" vAlign="end">
              <Selector label="Category" value={category ?? undefined} onChange={setCategory} options={options.categories} hasSearch width={260} />
              <Selector label="City" value={city ?? undefined} onChange={setCity} options={options.cities} hasSearch width={220} />
              <Button label="Search" type="submit" variant="primary" isLoading={isSearching} />
            </HStack>
            {isSearching && <Text type="supporting">Searching public map data. This can take up to 30 seconds.</Text>}
          </VStack>
        </form>
      </Card>

      {result && (
        <Banner status={result.new ? 'success' : 'info'} collapsible={false}
          title={`Found ${num(result.found)} businesses: ${num(result.new)} new, ${num(result.duplicates)} already known`} />
      )}

      <SegmentedControl label="Prospect status" value={tab} onChange={v => setTab(v as Prospect['status'])}>
        <SegmentedControlItem value="new" label="To review" />
        <SegmentedControlItem value="accepted" label="Accepted" />
        <SegmentedControlItem value="dismissed" label="Dismissed" />
      </SegmentedControl>

      {listError ? <ErrorState error={listError} title="Could not load prospects" onRetry={loadList} />
        : !items ? <Spinner label="Loading prospects" />
        : items.length === 0 ? <EmptyState title={tab === 'new' ? 'Nothing to review' : `No ${tab} prospects`} description={tab === 'new' ? 'Run a search above to find businesses.' : undefined} />
        : (
          <List hasDividers>
            {items.map(p => (
              <ListItem
                key={p.id} itemKey={p.id} align="start"
                label={<Text weight="bold">{p.name}</Text>}
                description={
                  <VStack gap={1}>
                    <Text type="supporting">{p.category} · {p.city}{p.address ? ` · ${p.address}` : ''}</Text>
                    <HStack gap={3} wrap="wrap">
                      {p.phone && <Text type="supporting">{p.phone}</Text>}
                      {p.email && <Text type="supporting">{p.email} (not verified)</Text>}
                      {p.website && <External href={p.website}>Website</External>}
                      {p.source_url && <External href={p.source_url}>Map source</External>}
                    </HStack>
                    {p.duplicate_of && (
                      <HStack gap={2} vAlign="center" wrap="wrap">
                        <Badge label="Possible duplicate" variant="warning" />
                        <Link href={`/leads/${p.duplicate_of.id}`}>{p.duplicate_of.company}</Link>
                      </HStack>
                    )}
                    <Text type="supporting">Found {formatTime(p.found_at, true)}</Text>
                  </VStack>
                }
                endContent={
                  <HStack gap={2}>
                    {p.status !== 'accepted' && <Button label={`Accept ${p.name}`} variant="primary" size="sm" isLoading={busy === p.id} onClick={() => void setStatus(p, 'accepted')}>Accept</Button>}
                    {p.status !== 'dismissed' && <Button label={`Dismiss ${p.name}`} variant="secondary" size="sm" isLoading={busy === p.id} onClick={() => void setStatus(p, 'dismissed')}>Dismiss</Button>}
                    {p.status !== 'new' && <Button label={`Move ${p.name} back to review`} variant="ghost" size="sm" isLoading={busy === p.id} onClick={() => void setStatus(p, 'new')}>Undo</Button>}
                  </HStack>
                }
              />
            ))}
          </List>
        )}
      <StackItem><Text type="supporting">Accepted prospects stay here; they are not added to the imported leads.</Text></StackItem>
    </VStack>
  );
}
