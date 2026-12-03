'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { createContext, useContext, useId, useState, useTransition, type ComponentProps, type FormEvent, type ReactNode } from 'react';
import styles from './charts.module.css';

type Scope = 'page' | 'matrix';
type NavigationRequest = { scope: Scope; source: string };
type Navigation = {
  pending: NavigationRequest | null;
  navigate: (href: string, request: NavigationRequest) => void;
};

const NavigationContext = createContext<Navigation | null>(null);

function useAnalysisNavigation() {
  const navigation = useContext(NavigationContext);
  if (!navigation) throw new Error('O estado de navegação de análises precisa do layout da página.');
  return navigation;
}

export function AnalysisNavigation({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [request, setRequest] = useState<NavigationRequest | null>(null);
  const [pending, startTransition] = useTransition();

  function navigate(href: string, next: NavigationRequest) {
    setRequest(next);
    startTransition(() => router.push(href));
  }

  return <NavigationContext.Provider value={{ pending: pending ? request : null, navigate }}>
    {children}
  </NavigationContext.Provider>;
}

export function AnalysisFilterNavigation({ children, scope }: { children: ReactNode; scope: Scope }) {
  const { navigate, pending } = useAnalysisNavigation();
  const source = useId();

  function submit(event: FormEvent<HTMLDivElement>) {
    const form = event.target;
    if (event.defaultPrevented || !(form instanceof HTMLFormElement) || form.method !== 'get' || form.target) return;
    const destination = new URL(form.action);
    if (destination.origin !== window.location.origin) return;
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const query = new URLSearchParams();
    for (const [name, value] of new FormData(form, submitter)) {
      if (typeof value !== 'string') return;
      query.append(name, value);
    }
    destination.search = query.toString();
    event.preventDefault();
    navigate(destination.pathname + destination.search + destination.hash, { scope, source });
  }

  return <div onSubmit={submit}>
    {children}
    <p className={styles.navigationStatus} role="status">
      {pending?.source === source && (scope === 'page' ? 'Aplicando filtros do catálogo…' : 'Atualizando a matriz da BNCC…')}
    </p>
  </div>;
}

type MatrixLinkProps = Omit<ComponentProps<typeof Link>, 'href' | 'onNavigate' | 'prefetch'> & { href: string };

export function MatrixNavigationLink({ href, children, ...props }: MatrixLinkProps) {
  const { navigate, pending } = useAnalysisNavigation();
  const source = useId();
  return <Link {...props} href={href} prefetch={false} onNavigate={event => {
    event.preventDefault();
    navigate(href, { scope: 'matrix', source });
  }}>
    {children}
    <span className={styles.navigationStatus} role="status">
      {pending?.source === source && ' · Carregando…'}
    </span>
  </Link>;
}

export function AnalysisResultRegion({ children, scope }: { children: ReactNode; scope: Scope }) {
  const { pending } = useAnalysisNavigation();
  return <div aria-busy={pending?.scope === 'page' || pending?.scope === scope || undefined}>{children}</div>;
}
