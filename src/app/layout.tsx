import type { Metadata } from 'next';
import { Suspense } from 'react';
import { GlobalFooter, GlobalFooterFallback, GlobalHeader, GlobalHeaderFallback } from '@/components/global-navigation';
import './globals.css';
const name=process.env.NEXT_PUBLIC_PRODUCT_NAME??'Currículos Abertos';
export const metadata: Metadata={title:{default:name,template:`%s · ${name}`},description:'Consulte aprendizagens, confira fontes e compare referenciais curriculares brasileiros. Dados com proveniência e versões explícitas.'};
export default function RootLayout({children}:{children:React.ReactNode}){return <html lang="pt-BR"><body><a className="skip-link" href="#conteudo">Pular para o conteúdo</a><Suspense fallback={<GlobalHeaderFallback name={name}/>}><GlobalHeader name={name}/></Suspense><main id="conteudo" tabIndex={-1}>{children}</main><Suspense fallback={<GlobalFooterFallback/>}><GlobalFooter name={name}/></Suspense></body></html>}
