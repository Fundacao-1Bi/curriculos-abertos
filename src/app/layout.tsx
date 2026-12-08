import { SITE_NAME, SITE_ORIGIN } from '@/shared/seo';
import type { Metadata } from 'next';
import { Suspense } from 'react';
import { GlobalFooter, GlobalFooterFallback, GlobalHeader, GlobalHeaderFallback } from '@/components/global-navigation';
import './globals.css';
const name = SITE_NAME;
export const metadata: Metadata = {
  metadataBase: new URL(SITE_ORIGIN),
  title: { default: name, template: `%s · ${name}` },
  description: 'Consulte a BNCC, encontre aprendizagens por etapa e compare os currículos dos estados e do Distrito Federal.',
};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="pt-BR"><body><a className="skip-link" href="#conteudo">Pular para o conteúdo</a><Suspense fallback={<GlobalHeaderFallback name={name}/>}><GlobalHeader name={name}/></Suspense><main id="conteudo" tabIndex={-1}>{children}</main><Suspense fallback={<GlobalFooterFallback/>}><GlobalFooter name={name}/></Suspense></body></html>}
