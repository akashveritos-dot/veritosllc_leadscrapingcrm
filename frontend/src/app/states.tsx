import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {EmptyState} from '@astryxdesign/core/EmptyState';
import {Icon} from '@astryxdesign/core/Icon';
import {LockClosedIcon, MapIcon} from '@heroicons/react/24/outline';
import {ApiError, errorMessage} from '../lib/api';

export function NoAccess() {
  return (
    <EmptyState
      headingLevel={1}
      icon={<Icon icon={LockClosedIcon} size="lg" />}
      title="You don't have access"
      description="Your role does not include this page. Ask an administrator if you need it."
      actions={<Button label="Go to home" href="/" variant="secondary" />}
    />
  );
}

export function NotFound() {
  return (
    <EmptyState
      headingLevel={1}
      icon={<Icon icon={MapIcon} size="lg" />}
      title="Page not found"
      description="The address may be mistyped, or the page has moved."
      actions={<Button label="Go to home" href="/" variant="secondary" />}
    />
  );
}

/** Shows "no access" for a backend 403, otherwise an error banner with an optional retry. */
export function ErrorState({error, title, onRetry}: {error: unknown; title: string; onRetry?: () => void}) {
  if (error instanceof ApiError && error.status === 403 && error.detail === 'forbidden') return <NoAccess />;
  return (
    <Banner
      status="error"
      title={title}
      description={errorMessage(error)}
      collapsible={false}
      endContent={onRetry && <Button label="Try again" variant="secondary" size="sm" onClick={onRetry} />}
    />
  );
}
