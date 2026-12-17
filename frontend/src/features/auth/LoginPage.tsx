import {useState, type FormEvent, type ReactNode} from 'react';
import {Banner} from '@astryxdesign/core/Banner';
import {Button} from '@astryxdesign/core/Button';
import {Card} from '@astryxdesign/core/Card';
import {Center} from '@astryxdesign/core/Center';
import {Icon} from '@astryxdesign/core/Icon';
import {VStack} from '@astryxdesign/core/Layout';
import {Heading, Text} from '@astryxdesign/core/Text';
import {TextInput} from '@astryxdesign/core/TextInput';
import {BuildingOffice2Icon} from '@heroicons/react/24/outline';
import {useAuth} from '../../app/auth';
import {errorMessage} from '../../lib/api';

/** Centered card frame shared by the sign-in and forced password-change screens (no app shell). */
export function AuthFrame({title, subtitle, children}: {title: string; subtitle: string; children: ReactNode}) {
  return (
    <Center role="main" axis="both" padding={6} minHeight="100dvh">
      <VStack gap={4} hAlign="stretch" width="100%" maxWidth={400}>
        <VStack gap={2} hAlign="center">
          <Icon icon={BuildingOffice2Icon} size="lg" />
          <Text type="body" weight="bold" size="lg">Veritos CRM</Text>
        </VStack>
        <Card padding={8} width="100%">
          <VStack gap={4} hAlign="stretch">
            <VStack gap={1} hAlign="center">
              <Heading level={2} accessibilityLevel={1}>{title}</Heading>
              <Text type="body" color="secondary" size="sm">{subtitle}</Text>
            </VStack>
            {children}
          </VStack>
        </Card>
      </VStack>
    </Center>
  );
}

export default function LoginPage() {
  const {login} = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError('Enter your email and password.');
      return;
    }
    setIsLoading(true);
    setError('');
    try {
      await login(email.trim(), password);
    } catch (err) {
      setError(errorMessage(err));
      setPassword('');
      setIsLoading(false);
    }
  };

  return (
    <AuthFrame title="Sign in" subtitle="Use the account your administrator created for you.">
      <form onSubmit={submit} noValidate>
        <VStack gap={4} hAlign="stretch">
          {error && <Banner status="error" title={error} collapsible={false} />}
          <TextInput label="Email" type="email" autoComplete="username" value={email} onChange={setEmail} size="lg" isRequired hasAutoFocus />
          <TextInput label="Password" type="password" autoComplete="current-password" value={password} onChange={setPassword} size="lg" isRequired />
          <Button label="Sign in" type="submit" variant="primary" size="lg" isLoading={isLoading} />
        </VStack>
      </form>
    </AuthFrame>
  );
}
