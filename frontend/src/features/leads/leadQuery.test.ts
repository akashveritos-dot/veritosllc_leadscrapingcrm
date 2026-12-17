import {describe, expect, it} from 'vitest';
import {apiQuery, chips, clearFilters, describeActivity, parseResearch, readView, removeValue, setParam} from './leadQuery';

const sp = (s: string) => new URLSearchParams(s);

describe('readView', () => {
  it('defaults to score descending, page 1, 25 per page', () => {
    expect(readView(sp(''))).toEqual({q: '', sort: 'score', dir: 'desc', page: 1, pageSize: 25});
  });
  it('rejects unknown sort, direction, page and page size values', () => {
    expect(readView(sp('sort=drop&dir=up&page=-3&page_size=999'))).toEqual({q: '', sort: 'score', dir: 'desc', page: 1, pageSize: 25});
    expect(readView(sp('sort=city&dir=asc&page=4&page_size=100&q=tampa'))).toEqual({q: 'tampa', sort: 'city', dir: 'asc', page: 4, pageSize: 100});
  });
});

describe('apiQuery', () => {
  it('passes known parameters, keeps repeats and drops unknown or empty ones', () => {
    const q = sp(apiQuery(sp('group=Healthcare&group=Construction+and+trades&tab=x&city=&email=has&evil=1')));
    expect(q.getAll('group')).toEqual(['Healthcare', 'Construction and trades']);
    expect(q.get('email')).toBe('has');
    expect(q.has('tab') || q.has('evil') || q.has('city')).toBe(false);
  });
});

describe('setParam / removeValue / clearFilters', () => {
  it('sets repeated values and goes back to page 1', () => {
    const n = setParam(sp('page=3&sort=city'), 'status', ['new', 'contacted']);
    expect(n.getAll('status')).toEqual(['new', 'contacted']);
    expect(n.has('page')).toBe(false);
    expect(n.get('sort')).toBe('city');
  });
  it('keeps the page when the page itself changes, and removes a key with null', () => {
    expect(setParam(sp('city=Tampa'), 'page', '2').get('page')).toBe('2');
    expect(setParam(sp('city=Tampa'), 'city', null).has('city')).toBe(false);
  });
  it('removes one value of a repeated filter', () => {
    expect(removeValue(sp('city=Tampa&city=Miami'), 'city', 'Tampa').getAll('city')).toEqual(['Miami']);
  });
  it('clear keeps sort, direction and page size only', () => {
    expect(clearFilters(sp('q=x&city=Tampa&sort=city&dir=asc&page_size=50&page=3')).toString()).toBe('sort=city&dir=asc&page_size=50');
  });
});

describe('chips', () => {
  it('labels every active filter value in plain words', () => {
    const labels = chips(sp('q=fleet&status=follow_up&list=top600&assigned=3&assigned=me&min_score=70&group=Healthcare'), {'3': 'Ann'}).map(c => c.label);
    expect(labels).toEqual(['Search: fleet', 'Industry group: Healthcare', 'Status: Follow up', 'List: Top 600', 'Assigned to Ann', 'Assigned to me', 'Score from: 70']);
  });
});

describe('parseResearch', () => {
  it('splits the four labelled lines', () => {
    const r = parseResearch('About: A fleet.\nMay need: Dispatch.\nHow it helps: Saves time.\nAsk on the call: How many trucks?');
    expect(r.map(l => l.label)).toEqual(['About', 'May need', 'How it helps', 'Ask on the call']);
    expect(r[3].text).toBe('How many trucks?');
  });
  it('keeps unlabelled text and copes with empty input', () => {
    expect(parseResearch('free text\nmore\nabout: lower case')).toEqual([{label: 'Notes', text: 'free text\nmore'}, {label: 'About', text: 'lower case'}]);
    expect(parseResearch(null)).toEqual([]);
  });
});

describe('describeActivity', () => {
  it('describes status and assignment changes', () => {
    expect(describeActivity({action: 'lead.status_changed', before: {status: 'new'}, after: {status: 'follow_up'}})).toBe('Status changed from New to Follow up');
    expect(describeActivity({action: 'lead.assigned', before: {assigned_to: null}, after: {assigned_to: {id: 3, name: 'Ann'}}})).toBe('Assigned to Ann');
    expect(describeActivity({action: 'lead.assigned', before: {assigned_to: {id: 3, name: 'Ann'}}, after: {assigned_to: null}})).toBe('Unassigned (was Ann)');
    expect(describeActivity({action: 'lead.note_added', before: null, after: null})).toBe('Note added');
  });
});
