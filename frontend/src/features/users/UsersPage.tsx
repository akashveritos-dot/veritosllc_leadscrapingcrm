import {useCallback, useEffect, useState, type FormEvent} from 'react';
import {AlertDialog} from '@astryxdesign/core/AlertDialog';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {CodeBlock} from '@astryxdesign/core/CodeBlock';
import {Dialog, DialogHeader} from '@astryxdesign/core/Dialog';
import {DropdownMenu} from '@astryxdesign/core/DropdownMenu';
import {Icon} from '@astryxdesign/core/Icon';
import {HStack, StackItem, VStack} from '@astryxdesign/core/Layout';
import {List, ListItem} from '@astryxdesign/core/List';
import {Selector} from '@astryxdesign/core/Selector';
import {Spinner} from '@astryxdesign/core/Spinner';
import {StatusDot} from '@astryxdesign/core/StatusDot';
import {Table, pixel, proportional, type TableColumn} from '@astryxdesign/core/Table';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {VisuallyHidden} from '@astryxdesign/core/VisuallyHidden';
import {EllipsisHorizontalIcon, KeyIcon, LockOpenIcon, NoSymbolIcon, CheckCircleIcon, UserPlusIcon, ShieldCheckIcon} from '@heroicons/react/24/outline';
import {ROLE_LABEL, useAuth, type Role} from '../../app/auth';
import {useIsNarrow} from '../../app/responsive';
import {ErrorState} from '../../app/states';
import {errorMessage, formatTime, request} from '../../lib/api';

type UserRow = {
  id: number; email: string; name: string; role: Role; is_active: boolean; must_change_password: boolean;
  locked_until: string | null; last_login_at: string | null; created_at: string;
};
type Status = 'active' | 'disabled' | 'locked';
type Confirm = {title: string; description: string; actionLabel: string; isDestructive?: boolean; run: () => Promise<void>};
type Secret = {email: string; password: string};

const ROLES = Object.keys(ROLE_LABEL) as Role[];
const STATUS: Record<Status, {label: string; dot: 'success' | 'neutral' | 'warning'}> = {
  active: {label: 'Active', dot: 'success'},
  disabled: {label: 'Disabled', dot: 'neutral'},
  locked: {label: 'Locked', dot: 'warning'},
};

export const userStatus = (u: Pick<UserRow, 'is_active' | 'locked_until'>, now = Date.now()): Status =>
  !u.is_active ? 'disabled' : u.locked_until && Date.parse(u.locked_until) > now ? 'locked' : 'active';

/** Shows a one-time temporary password. It lives only in this dialog's state and is dropped on close. */
function SecretDialog({secret, onClose}: {secret: Secret | null; onClose: () => void}) {
  return (
    <Dialog isOpen={secret !== null} onOpenChange={o => !o && onClose()} purpose="required" width={480}>
      <VStack gap={4} padding={6}>
        <DialogHeader title="Temporary password" subtitle={secret?.email} />
        <Banner status="warning" title="Copy it now. It will not be shown again." description="Share it with the user over a private channel. They must choose a new password when they first sign in." collapsible={false} />
        {secret && <CodeBlock code={secret.password} hasLanguageLabel={false} width="100%" />}
        <HStack hAlign="end"><Button label="Done" variant="primary" onClick={onClose} /></HStack>
      </VStack>
    </Dialog>
  );
}

function CreateUserDialog({isOpen, onClose, onCreated}: {isOpen: boolean; onClose: () => void; onCreated: (s: Secret) => void}) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<Role>('viewer');
  const [error, setError] = useState('');
  const [tried, setTried] = useState(false);
  const [isLoading, setIsLoading] = useState(false);

  const close = () => { setName(''); setEmail(''); setRole('viewer'); setError(''); setTried(false); onClose(); };
  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim());

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!name.trim() || !emailOk) return;
    setIsLoading(true);
    setError('');
    try {
      const r = await request<{user: UserRow; temporary_password: string}>('/api/users', {method: 'POST', body: {email: email.trim(), name: name.trim(), role}});
      close();
      onCreated({email: r.user.email, password: r.temporary_password});
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <Dialog isOpen={isOpen} onOpenChange={o => !o && close()} purpose="form" width={480}>
      <form onSubmit={submit} noValidate>
        <VStack gap={4} padding={6}>
          <DialogHeader title="Create user" subtitle="They get a temporary password and must change it at first sign-in." onOpenChange={o => !o && close()} />
          {error && <Banner status="error" title={error} collapsible={false} />}
          <TextInput label="Full name" value={name} onChange={setName} isRequired autoComplete="off"
            status={tried && !name.trim() ? {type: 'error', message: 'Enter a name.'} : undefined} />
          <TextInput label="Email" type="email" value={email} onChange={setEmail} isRequired autoComplete="off"
            status={tried && !emailOk ? {type: 'error', message: 'Enter a valid email address.'} : undefined} />
          <Selector label="Role" value={role} onChange={v => v && setRole(v as Role)}
            options={ROLES.map(r => ({value: r, label: ROLE_LABEL[r]}))}
            description="Give the least access the person needs." />
          <HStack gap={3} hAlign="end">
            <Button label="Cancel" variant="secondary" onClick={close} />
            <Button label="Create user" type="submit" variant="primary" isLoading={isLoading} />
          </HStack>
        </VStack>
      </form>
    </Dialog>
  );
}

export default function UsersPage() {
  const {user: me} = useAuth();
  const showToast = useToast();
  const [users, setUsers] = useState<UserRow[] | null>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [secret, setSecret] = useState<Secret | null>(null);
  const [confirm, setConfirm] = useState<Confirm | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const isNarrow = useIsNarrow();

  const load = useCallback(() => {
    setLoadError(null);
    request<UserRow[]>('/api/users').then(setUsers).catch(setLoadError);
  }, []);
  useEffect(load, [load]);

  const patch = async (u: UserRow, body: Record<string, unknown>, done: string) => {
    try {
      const updated = await request<UserRow>(`/api/users/${u.id}`, {method: 'PATCH', body});
      setUsers(list => list && list.map(x => (x.id === u.id ? updated : x)));
      showToast({body: done});
    } catch (err) {
      showToast({body: `${u.name}: ${errorMessage(err)}`, type: 'error'});
    }
  };

  const resetPassword = async (u: UserRow) => {
    try {
      const r = await request<{temporary_password: string}>(`/api/users/${u.id}/reset-password`, {method: 'POST'});
      load();
      setSecret({email: u.email, password: r.temporary_password});
    } catch (err) {
      showToast({body: `${u.name}: ${errorMessage(err)}`, type: 'error'});
    }
  };

  const runConfirm = async () => {
    if (!confirm) return;
    setIsBusy(true);
    await confirm.run();
    setIsBusy(false);
    setConfirm(null);
  };

  if (loadError) return <ErrorState error={loadError} title="Could not load users" onRetry={load} />;
  if (!users) return <Spinner label="Loading users" />;

  const menu = (u: UserRow) => {
    const self = u.id === me?.id;
    const selfNote = self ? 'Not available for your own account' : undefined;
    return (
      <DropdownMenu
        button={{label: `Actions for ${u.name}`, variant: 'ghost', size: 'sm', icon: <Icon icon={EllipsisHorizontalIcon} size="sm" />, isIconOnly: true}}
        hasChevron={false}
        alignment="end"
        items={[
          {
            label: 'Change role', icon: ShieldCheckIcon, isDisabled: self, description: selfNote,
            items: ROLES.filter(r => r !== u.role).map(r => ({
              label: ROLE_LABEL[r],
              onClick: () => setConfirm({
                title: `Change ${u.name}'s role to ${ROLE_LABEL[r]}?`,
                description: 'Their access changes on their next request.',
                actionLabel: 'Change role',
                run: () => patch(u, {role: r}, `${u.name} is now ${ROLE_LABEL[r]}.`),
              }),
            })),
          },
          ...(userStatus(u) === 'locked' ? [{label: 'Unlock', icon: LockOpenIcon, onClick: () => void patch(u, {unlock: true}, `${u.name} is unlocked.`)}] : []),
          {
            label: 'Reset password', icon: KeyIcon,
            onClick: () => setConfirm({
              title: `Reset ${u.name}'s password?`,
              description: 'Their current password stops working and all their sessions are signed out. You will see a temporary password once.',
              actionLabel: 'Reset password',
              run: () => resetPassword(u),
            }),
          },
          {type: 'divider' as const},
          u.is_active
            ? {
                label: 'Disable account', icon: NoSymbolIcon, variant: 'destructive' as const, isDisabled: self, description: selfNote,
                onClick: () => setConfirm({
                  title: `Disable ${u.name}?`,
                  description: 'They are signed out at once and cannot sign in until enabled again. Their history is kept.',
                  actionLabel: 'Disable', isDestructive: true,
                  run: () => patch(u, {is_active: false}, `${u.name} is disabled.`),
                }),
              }
            : {label: 'Enable account', icon: CheckCircleIcon, onClick: () => void patch(u, {is_active: true}, `${u.name} is enabled.`)},
        ]}
      />
    );
  };

  const status = (u: UserRow) => {
    const s = STATUS[userStatus(u)];
    return (
      <VStack gap={0.5}>
        <HStack gap={2} vAlign="center"><StatusDot variant={s.dot} label={s.label} /><Text>{s.label}</Text></HStack>
        {u.must_change_password && <Text type="supporting">Must change password</Text>}
      </VStack>
    );
  };

  const name = (u: UserRow) => `${u.name}${u.id === me?.id ? ' (you)' : ''}`;
  const lastLogin = (u: UserRow) => (u.last_login_at ? formatTime(u.last_login_at, true) : 'Never');

  const columns: TableColumn<UserRow>[] = [
    {key: 'name', header: 'Name', width: proportional(1, {minWidth: 140}), renderCell: u => <Text maxLines={1}>{name(u)}</Text>},
    {key: 'email', header: 'Email', width: proportional(1.4, {minWidth: 180}), renderCell: u => <Text color="secondary" maxLines={1}>{u.email}</Text>},
    {key: 'role', header: 'Role', width: pixel(128), renderCell: u => <Text>{ROLE_LABEL[u.role]}</Text>},
    {key: 'status', header: 'Status', width: pixel(184), renderCell: status},
    {key: 'last_login_at', header: 'Last sign-in', width: pixel(216), renderCell: u => <Text type="supporting">{lastLogin(u)}</Text>},
    {key: 'actions', header: <VisuallyHidden>Actions</VisuallyHidden>, width: pixel(72), align: 'end', renderCell: menu},
  ];

  return (
    <VStack gap={6}>
      <HStack wrap="wrap" gap={3} vAlign="center">
        <StackItem size="fill">
          <VStack gap={1}>
            <Heading level={1}>Users</Heading>
            <Text type="supporting">{users.length} {users.length === 1 ? 'user' : 'users'}. Roles decide what each person can see and do.</Text>
          </VStack>
        </StackItem>
        <Button label="Create user" variant="primary" icon={<Icon icon={UserPlusIcon} />} onClick={() => setIsCreating(true)} />
      </HStack>
      {isNarrow ? (
        <List hasDividers>
          {users.map(u => (
            <ListItem
              key={u.id} itemKey={u.id} align="start"
              label={<Text weight="bold">{name(u)}</Text>}
              description={
                <VStack gap={1}>
                  <Text type="supporting">{u.email}</Text>
                  <Text type="supporting">{ROLE_LABEL[u.role]} · Last sign-in: {lastLogin(u)}</Text>
                  {status(u)}
                </VStack>
              }
              endContent={menu(u)}
            />
          ))}
        </List>
      ) : (
        <Table<UserRow> data={users} columns={columns} idKey="id" dividers="rows" hasHover />
      )}
      <CreateUserDialog isOpen={isCreating} onClose={() => setIsCreating(false)} onCreated={s => { setSecret(s); load(); }} />
      <SecretDialog secret={secret} onClose={() => setSecret(null)} />
      <AlertDialog
        isOpen={confirm !== null}
        onOpenChange={o => !o && !isBusy && setConfirm(null)}
        title={confirm?.title ?? ''}
        description={confirm?.description ?? ''}
        actionLabel={confirm?.actionLabel ?? 'Confirm'}
        actionVariant={confirm?.isDestructive ? 'destructive' : 'primary'}
        isActionLoading={isBusy}
        onAction={() => void runConfirm()}
      />
    </VStack>
  );
}
