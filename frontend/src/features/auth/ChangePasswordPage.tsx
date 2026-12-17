import {useState, type FormEvent} from 'react';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {HStack, VStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {useToast} from '@astryxdesign/core/Toast';
import {useAuth} from '../../app/auth';
import {errorMessage} from '../../lib/api';
import {AuthFrame} from './LoginPage';

const MIN = 12;

/** `forced`: shown instead of the app while the account must change its password. */
export default function ChangePasswordPage({forced = false}: {forced?: boolean}) {
  const {changePassword, logout} = useAuth();
  const showToast = useToast();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [tried, setTried] = useState(false);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const tooShort = next.length < MIN;
  const mismatch = confirm !== next;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!current || tooShort || mismatch) return;
    setIsLoading(true);
    setError('');
    try {
      await changePassword(current, next);
      setCurrent(''); setNext(''); setConfirm(''); setTried(false);
      if (!forced) showToast({body: 'Password changed. Other sessions were signed out.'});
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setIsLoading(false);
    }
  };

  const form = (
    <form onSubmit={submit} noValidate>
      <VStack gap={4} hAlign="stretch">
        {error && <Banner status="error" title={error} collapsible={false} />}
        <TextInput
          label="Current password" type="password" autoComplete="current-password" value={current} onChange={setCurrent} isRequired
          status={tried && !current ? {type: 'error', message: 'Enter your current password.'} : undefined}
        />
        <TextInput
          label="New password" type="password" autoComplete="new-password" value={next} onChange={setNext} isRequired
          description={`At least ${MIN} characters. A long phrase works well. Avoid your email address and common passwords.`}
          status={tried && tooShort ? {type: 'error', message: `Use at least ${MIN} characters.`} : undefined}
        />
        <TextInput
          label="Confirm new password" type="password" autoComplete="new-password" value={confirm} onChange={setConfirm} isRequired
          status={tried && mismatch ? {type: 'error', message: 'The passwords do not match.'} : undefined}
        />
        <HStack gap={3} wrap="wrap">
          <Button label="Change password" type="submit" variant="primary" isLoading={isLoading} />
          {forced && <Button label="Log out" variant="ghost" onClick={() => void logout()} />}
        </HStack>
      </VStack>
    </form>
  );

  if (forced) {
    return (
      <AuthFrame title="Choose a new password" subtitle="Your account uses a temporary password. Set your own to continue.">
        {form}
      </AuthFrame>
    );
  }
  return (
    <VStack gap={6} width="100%" maxWidth={480}>
      <VStack gap={1}>
        <Heading level={1}>Change password</Heading>
        <Text type="supporting">Changing your password signs out your other sessions.</Text>
      </VStack>
      {form}
    </VStack>
  );
}
