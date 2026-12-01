import { Heading, queryFrom, type SearchParams } from '@/components/view';
import { ContributionForm } from '@/components/actions';

export const metadata = { title: 'Sugerir uma correção' };

export default async function Contribute({ searchParams }: { searchParams: SearchParams }) {
  const query = await queryFrom(searchParams);

  return <>
    <Heading title="Sugerir uma correção">
      <p>Encontrou um erro no texto, um vínculo com a BNCC que precisa de revisão ou um documento que falta no catálogo? Envie sua sugestão.</p>
    </Heading>
    <ContributionForm recordUrl={typeof query.record_url === 'string' ? query.record_url : ''}/>
  </>;
}
