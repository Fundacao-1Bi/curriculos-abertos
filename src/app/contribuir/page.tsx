import { noIndex, pageMetadata } from '@/shared/seo';
import { Heading, queryFrom, type SearchParams } from '@/components/view';
import { ContributionForm } from '@/components/actions';

export async function generateMetadata({ searchParams }: { searchParams: SearchParams }) {
  const params = await searchParams;
  if (Object.keys(params).some(key => !key.startsWith('utm_') && key !== 'gclid')) {
    return { title: 'Sugerir uma correção', robots: noIndex };
  }
  return pageMetadata('/contribuir', 'Sugerir uma correção',
    'Envie uma correção sobre um currículo, uma habilidade ou uma fonte no catálogo Currículos Abertos.');
}

export default async function Contribute({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);

  return <>
    <Heading title="Sugerir uma correção">
      <p>Encontrou um erro no texto, uma relação incorreta com a Base Nacional Comum Curricular (BNCC) ou um documento que falta no catálogo? Envie sua sugestão.</p>
    </Heading>
    <ContributionForm recordUrl={typeof query.record_url === 'string' ? query.record_url : ''}/>
  </>;
}
