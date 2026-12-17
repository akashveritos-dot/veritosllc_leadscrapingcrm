import {describe, expect, it} from 'vitest';
import {visibleNav} from './nav';

const paths = (perms: string[]) => visibleNav(perms).flatMap(g => g.items.map(i => i.path));

describe('visibleNav', () => {
  it('shows each page only with its permission', () => {
    expect(paths(['leads.read', 'import.read', 'audit.read', 'users.manage'])).toEqual(['/leads', '/import', '/users', '/audit']);
    expect(paths(['leads.read', 'import.read', 'audit.read'])).toEqual(['/leads', '/import', '/audit']);
  });
  it('drops empty groups for roles without admin pages', () => {
    expect(visibleNav(['leads.read']).map(g => g.title)).toEqual(['Workspace']);
    expect(visibleNav([])).toEqual([]);
  });
});
