'use client';

import Link from 'next/link';
import { useSearchParams } from 'next/navigation';

function publicationHref(path:string,publication:string|null):string {
 if(!publication)return path;
 const query=new URLSearchParams({publication});
 return `${path}?${query}`;
}

export function GlobalHeaderContent({name,publication}:{name:string;publication:string|null}) {
 const href=(path:string)=>publicationHref(path,publication);
 return <header className="site-header"><div className="header-inner"><Link href={href('/')} className="brand"><span className="brand-mark" aria-hidden="true">ca<span>↗</span></span><span>{name}</span></Link><nav aria-label="Navegação principal"><Link href={href('/buscar')}>Explorar</Link><Link href={href('/comparar')}>Comparar</Link><Link href={href('/analises')}>Analisar</Link><Link href={href('/fontes')}>Fontes</Link><Link href={href('/desenvolvedores')} className="dev-link">API & MCP <span aria-hidden="true">↗</span></Link></nav></div></header>;
}

export function GlobalFooterContent({name,publication}:{name:string;publication:string|null}) {
 const href=(path:string)=>publicationHref(path,publication);
 return <footer className="site-footer"><div><Link href={href('/')} className="footer-name">{name}</Link><p>Referenciais curriculares com contexto, fontes e transparência.</p><p className="footer-note">A jurisdição estadual não comprova adoção por todas as redes municipais. As análises deste projeto não representam homologação institucional.</p></div><nav aria-label="Navegação complementar"><Link href={href('/publicacoes')}>Publicações e versões</Link><Link href={href('/downloads')}>Downloads e direitos</Link><Link href={href('/contribuir')}>Contribuir</Link><Link href="/admin">Administração</Link></nav><span className="footer-index">BR / 27 UFs</span></footer>;
}

export function GlobalHeader({name}:{name:string}) {return <GlobalHeaderContent name={name} publication={useSearchParams().get('publication')}/>;}
export function GlobalFooter({name}:{name:string}) {return <GlobalFooterContent name={name} publication={useSearchParams().get('publication')}/>;}

// The root layout cannot read the request query on the server. Keep the fallback
// navigable without implying that an unknown historical publication is pinned.
export function GlobalHeaderFallback({name}:{name:string}) {
 return <header className="site-header"><div className="header-inner"><span className="brand"><span className="brand-mark" aria-hidden="true">ca<span>↗</span></span><span>{name}</span></span><nav aria-label="Navegação provisória"><a href="#conteudo">Ir ao conteúdo</a><Link href="/publicacoes">Publicações e versões</Link><span>Selecione a versão novamente no catálogo.</span></nav></div></header>;
}

export function GlobalFooterFallback() {
 return <footer className="site-footer"><nav aria-label="Navegação complementar provisória"><Link href="/publicacoes">Publicações e versões</Link><a href="#conteudo">Voltar ao conteúdo</a><span>Selecione a versão novamente no catálogo.</span></nav></footer>;
}
