import {AppShell} from '@astryxdesign/core/AppShell';
import {Icon} from '@astryxdesign/core/Icon';
import {NavIcon} from '@astryxdesign/core/NavIcon';
import {SideNav, SideNavItem, SideNavSection} from '@astryxdesign/core/SideNav';
import {TopNav, TopNavHeading} from '@astryxdesign/core/TopNav';
import {ArrowDownTrayIcon, BuildingOffice2Icon} from '@heroicons/react/24/outline';
import ImportReport from '../features/import/ImportReport';

// ponytail: one page in Stage 1; add React Router when Stage 2 brings more pages.
export default function App() {
  return (
    <AppShell
      contentPadding={6}
      topNav={
        <TopNav
          label="Main navigation"
          heading={<TopNavHeading heading="Veritos CRM" logo={<NavIcon icon={<Icon icon={BuildingOffice2Icon} size="sm" />} />} />}
        />
      }
      sideNav={
        <SideNav>
          <SideNavSection title="Administration">
            <SideNavItem label="Data import" icon={ArrowDownTrayIcon} href="/" isSelected />
          </SideNavSection>
        </SideNav>
      }>
      <ImportReport />
    </AppShell>
  );
}
