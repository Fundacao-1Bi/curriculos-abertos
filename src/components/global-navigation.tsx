'use client';

import Link from 'next/link';
import { usePathname, useSearchParams } from 'next/navigation';

function publicationHref(path: string, publication: string | null) {
  if (!publication) return path;
  return path + '?' + new URLSearchParams({ publication });
}

const navigation = [
  ['/buscar', 'Buscar'],
  ['/comparar', 'Comparar'],
  ['/analises', 'Gráficos'],
  ['/fontes', 'Fontes'],
  ['/desenvolvedores', 'Dados e API'],
];

export function GlobalHeaderContent({ name, publication, pathname }: {
  name: string; publication: string | null; pathname?: string;
}) {
  return <header className="site-header"><div className="header-inner">
    <Link href={publicationHref('/', publication)} className="brand">{name}</Link>
    <nav aria-label="Navegação principal">
      {navigation.map(([path, title]) => <Link key={path} href={publicationHref(path, publication)}
        aria-current={path === pathname ? 'page' : undefined}>{title}</Link>)}
    </nav>
  </div></header>;
}

export function GlobalFooterContent({ name, publication }: { name: string; publication: string | null }) {
  const href = (path: string) => publicationHref(path, publication);
  return <footer className="site-footer">
    <div className="footer-identity">
      <Link href={href('/')} className="footer-name">{name}</Link>
      <a className="footer-maintainer" href="https://www.fundacao1bi.com.br/">
        <span>Mantenedora</span>
        {/* eslint-disable-next-line @next/next/no-img-element -- Local logo already optimized for its display size. */}
        <img src="/fundacao-1bi.png" width={84} height={55} alt="Fundação 1Bi" />
      </a>
    </div>
    <nav aria-label="Navegação complementar">
      <Link href={href('/analises')}>Dados do catálogo</Link>
      <Link href={href('/publicacoes')}>Edições do catálogo</Link>
      <Link href={href('/downloads')}>Baixar dados</Link>
      <Link href={href('/contribuir')}>Sugerir uma correção</Link>
    </nav>
  </footer>;
}

export function GlobalHeader({ name }: { name: string }) {
  return <GlobalHeaderContent name={name} publication={useSearchParams().get('publication')} pathname={usePathname()} />;
}

export function GlobalFooter({ name }: { name: string }) {
  return <GlobalFooterContent name={name} publication={useSearchParams().get('publication')} />;
}

// A static fallback cannot pin navigation links to the requested edition.
export function GlobalHeaderFallback({ name }: { name: string }) {
  return <header className="site-header"><div className="header-inner">
    <span className="brand">{name}</span><a href="#conteudo">Ir ao conteúdo</a>
  </div></header>;
}

export function GlobalFooterFallback() {
  return <footer className="site-footer"><a href="#conteudo">Voltar ao conteúdo</a></footer>;
}
