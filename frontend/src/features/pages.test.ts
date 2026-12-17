import {describe, expect, it} from 'vitest';
import {auditQuery} from './audit/AuditPage';
import {userStatus} from './users/UsersPage';

describe('userStatus', () => {
  const now = Date.parse('2026-12-18T12:00:00Z');
  it('labels disabled, locked and active users', () => {
    expect(userStatus({is_active: false, locked_until: '2026-12-18T13:00:00Z'}, now)).toBe('disabled');
    expect(userStatus({is_active: true, locked_until: '2026-12-18T13:00:00Z'}, now)).toBe('locked');
    expect(userStatus({is_active: true, locked_until: '2026-12-18T11:00:00Z'}, now)).toBe('active');
    expect(userStatus({is_active: true, locked_until: null}, now)).toBe('active');
  });
});

describe('auditQuery', () => {
  it('sends paging, action and a whole-day UTC range', () => {
    const q = new URLSearchParams(auditQuery(' auth.login ', {start: '2026-12-01', end: '2026-12-02'}, 3));
    expect(q.get('page')).toBe('3');
    expect(q.get('page_size')).toBe('50');
    expect(q.get('action')).toBe('auth.login');
    expect(Date.parse(q.get('to')!) - Date.parse(q.get('from')!)).toBe(2 * 86400000 - 1);
    expect(q.get('from')).toMatch(/Z$/);
  });
  it('omits empty filters', () => {
    const q = new URLSearchParams(auditQuery('  ', null, 1));
    expect(q.has('action') || q.has('from') || q.has('to')).toBe(false);
  });
});
