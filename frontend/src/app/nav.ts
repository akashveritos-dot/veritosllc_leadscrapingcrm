import {ArrowDownTrayIcon, BriefcaseIcon, ClipboardDocumentListIcon, UsersIcon} from '@heroicons/react/24/outline';

export type NavItem = {path: string; label: string; perm: string; icon: typeof UsersIcon};

/** Side navigation, grouped. Each page needs one permission; the backend enforces the same one. */
export const NAV: {title: string; items: NavItem[]}[] = [
  {title: 'Workspace', items: [{path: '/leads', label: 'Leads', perm: 'leads.read', icon: BriefcaseIcon}]},
  {
    title: 'Administration',
    items: [
      {path: '/import', label: 'Data import', perm: 'import.read', icon: ArrowDownTrayIcon},
      {path: '/users', label: 'Users', perm: 'users.manage', icon: UsersIcon},
      {path: '/audit', label: 'Audit log', perm: 'audit.read', icon: ClipboardDocumentListIcon},
    ],
  },
];

/** Groups and items the user may see; empty groups are dropped. */
export const visibleNav = (permissions: string[]) =>
  NAV.map(g => ({...g, items: g.items.filter(i => permissions.includes(i.perm))})).filter(g => g.items.length > 0);
