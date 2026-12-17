import type {ComponentProps, ReactNode} from 'react';
import {BrowserRouter, Link as RRLink, Navigate, Route, Routes, useLocation, useNavigate} from 'react-router';
import {AppShell} from '@astryxdesign/core/AppShell';
import {Avatar} from '@astryxdesign/core/Avatar';
import {Center} from '@astryxdesign/core/Center';
import {DropdownMenu} from '@astryxdesign/core/DropdownMenu';
import {Icon} from '@astryxdesign/core/Icon';
import {VStack} from '@astryxdesign/core/Layout';
import {LinkProvider} from '@astryxdesign/core/Link';
import {NavIcon} from '@astryxdesign/core/NavIcon';
import {SideNav, SideNavItem, SideNavSection} from '@astryxdesign/core/SideNav';
import {Spinner} from '@astryxdesign/core/Spinner';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Text} from '@astryxdesign/core/Text';
import {TopNav, TopNavHeading} from '@astryxdesign/core/TopNav';
import {ArrowRightStartOnRectangleIcon, BuildingOffice2Icon, KeyIcon} from '@heroicons/react/24/outline';
import ChangePasswordPage from '../features/auth/ChangePasswordPage';
import LoginPage from '../features/auth/LoginPage';
import AuditPage from '../features/audit/AuditPage';
import ImportReport from '../features/import/ImportReport';
import LeadProfile from '../features/leads/LeadProfile';
import LeadsPage from '../features/leads/LeadsPage';
import UsersPage from '../features/users/UsersPage';
import {AuthProvider, ROLE_LABEL, useAuth} from './auth';
import {visibleNav} from './nav';
import {ErrorState, NoAccess, NotFound} from './states';

/** Every Astryx link goes through React Router, so navigation stays client-side. */
function RouterLink({href = '', ...props}: ComponentProps<'a'>) {
  return <RRLink to={href} {...props} />;
}

function Guard({perm, children}: {perm: string; children: ReactNode}) {
  return useAuth().can(perm) ? children : <NoAccess />;
}

function Home() {
  const {user} = useAuth();
  const first = visibleNav(user!.permissions)[0]?.items[0];
  if (first) return <Navigate to={first.path} replace />;
  return <EmptyState headingLevel={1} title={`Welcome, ${user!.name}`} description="Lead pages arrive in a later stage. Nothing else is available to your role yet." />;
}

function AccountMenu() {
  const {user, logout} = useAuth();
  const navigate = useNavigate();
  return (
    <DropdownMenu
      button={{label: `Account: ${user!.name}`, variant: 'ghost', icon: <Avatar name={user!.name} size="sm" />, children: user!.name}}
      alignment="end"
      header={
        <VStack gap={0.5} padding={3}>
          <Text weight="bold">{user!.name}</Text>
          <Text type="supporting">{user!.email}</Text>
          <Text type="supporting">Role: {ROLE_LABEL[user!.role]}</Text>
        </VStack>
      }
      items={[
        {label: 'Change password', icon: KeyIcon, onClick: () => navigate('/account/password')},
        {type: 'divider'},
        {label: 'Log out', icon: ArrowRightStartOnRectangleIcon, onClick: () => void logout()},
      ]}
    />
  );
}

function Shell() {
  const {user} = useAuth();
  const {pathname} = useLocation();
  return (
    <AppShell
      contentPadding={6}
      topNav={
        <TopNav
          label="Main navigation"
          heading={<TopNavHeading heading="Veritos CRM" headingHref="/" logo={<NavIcon icon={<Icon icon={BuildingOffice2Icon} size="sm" />} />} />}
          endContent={<AccountMenu />}
        />
      }
      sideNav={
        <SideNav>
          {visibleNav(user!.permissions).map(g => (
            <SideNavSection key={g.title} title={g.title}>
              {g.items.map(i => <SideNavItem key={i.path} label={i.label} icon={i.icon} href={i.path} isSelected={pathname.startsWith(i.path)} />)}
            </SideNavSection>
          ))}
        </SideNav>
      }>
      <Routes>
        <Route index element={<Home />} />
        <Route path="/leads" element={<Guard perm="leads.read"><LeadsPage /></Guard>} />
        <Route path="/leads/:id" element={<Guard perm="leads.read"><LeadProfile /></Guard>} />
        <Route path="/import" element={<Guard perm="import.read"><ImportReport /></Guard>} />
        <Route path="/users" element={<Guard perm="users.manage"><UsersPage /></Guard>} />
        <Route path="/audit" element={<Guard perm="audit.read"><AuditPage /></Guard>} />
        <Route path="/account/password" element={<ChangePasswordPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AppShell>
  );
}

function Gate() {
  const {user, bootError, retry} = useAuth();
  if (bootError) return <Center axis="both" padding={6} minHeight="100dvh"><ErrorState error={bootError} title="Could not reach Veritos CRM" onRetry={retry} /></Center>;
  if (user === undefined) return <Center axis="both" minHeight="100dvh"><Spinner label="Checking your session" /></Center>;
  if (!user) return <LoginPage />;
  if (user.must_change_password) return <ChangePasswordPage forced />;
  return <Shell />;
}

export default function App() {
  return (
    <BrowserRouter>
      <LinkProvider component={RouterLink}>
        <AuthProvider>
          <Gate />
        </AuthProvider>
      </LinkProvider>
    </BrowserRouter>
  );
}
