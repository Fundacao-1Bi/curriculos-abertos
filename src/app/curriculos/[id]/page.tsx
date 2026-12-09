import { cache } from 'react';
import { isIndexableEdition } from '@/domain/seo';
import { descriptionExcerpt, pageMetadata } from '@/shared/seo';
import Link from 'next/link';
import { HierarchyExplorer, type HierarchyNode } from '@/components/hierarchy';
import { getCurriculum, getStructure, searchLearnings } from '@/domain/service';
import { curriculumDetailQueries } from '@/domain/curriculum-detail-query';
import { canonicalParam, found, Heading, Publication, LearningCard, Empty, row, rows, string, queryFrom, url, type SearchParams, label, format } from '@/components/view';
import { UFS, type UF } from '@/shared/contracts';

export const dynamic = 'force-dynamic';

type CurriculumPageProps = { params: Promise<{ id: string }>; searchParams: SearchParams };

const readCurriculum = cache((id: string, publication?: string) => found(getCurriculum(id, { publication })));

export async function generateMetadata({ params, searchParams }: CurriculumPageProps) {
  const id = canonicalParam((await params).id);
  const { publication } = await queryFrom(searchParams);
  const [result, indexable] = await Promise.all([readCurriculum(id, publication), isIndexableEdition(publication)]);
  const curriculum = result.data;
  const details = [curriculum.issuer, curriculum.edition].filter(Boolean).join(' · ');
  return pageMetadata('/curriculos/' + encodeURIComponent(id), curriculum.title,
    descriptionExcerpt(`Consulte ${curriculum.title}, com organização curricular, aprendizagens e fontes.${details ? ' ' + details : ''}`),
    indexable);
}

export default async function Curriculum({ params, searchParams }: CurriculumPageProps) {
  const id = canonicalParam((await params).id);
  const query = await queryFrom(searchParams);
  const curriculum = await readCurriculum(id, query.publication);
  const c = row(curriculum.data);
  const fixed = { ...curriculumDetailQueries(query, id, curriculum.publication).scope, publication: curriculum.publication };
  const [structure, items] = await Promise.all([getStructure(id, fixed), searchLearnings({ ...fixed, limit: 10 })]);
  const nodes = rows(row(structure.hierarchy).nodes) as unknown as HierarchyNode[];
  const sections = rows(structure.data);
  const area = c.uf === 'BR' ? 'BNCC' : UFS[c.uf as UF] ?? string(c.uf);
  const description = [c.issuer, c.edition, Array.isArray(c.stages) && c.stages.map(s => label(String(s))).join(' · ')].filter(Boolean).join(' · ');

  return <>
    <Link className="back-link" href={c.uf === 'BR' ? url('/buscar', { uf: 'BR', publication: fixed.publication })
      : url('/ufs/' + string(c.uf), { publication: fixed.publication })}><span aria-hidden="true">← </span>{area}</Link>
    <Heading title={string(c.title)}>{description && <p>{description}</p>}</Heading>
    <div className="toolbar">
      <Link href={url('/buscar', fixed)}>Buscar neste currículo</Link>
      <Link href={url('/downloads', fixed)}>Baixar dados</Link>
      <Link href={url('/fontes', { publication: fixed.publication, uf: c.uf })}>Consultar documentos de {area}</Link>
    </div>
    {sections.length > 0 && <section className="section"><h2>Etapas e componentes</h2>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Etapas e componentes do currículo">
        <table aria-label="Etapas e componentes do currículo"><thead><tr><th scope="col">Etapa e componente</th><th scope="col">Anos ou faixas</th><th scope="col">Registros</th></tr></thead>
          <tbody>{sections.map((section, index) => {
            const title = [label(String(section.stage)), section.area, section.component].filter(Boolean).join(' · ');
            const years = [section.year_labels, section.age_groups].flatMap(value => Array.isArray(value) ? value : []).join(', ');
            return <tr key={index}><th scope="row"><Link href={url('/buscar', { ...fixed, stage: section.stage, component: section.component, area: section.area })}>{title}</Link></th>
              <td>{years || 'Não informados'}</td><td>{format(section.item_count)}</td></tr>;
          })}</tbody>
        </table>
      </div>
      {nodes.length > 0 && <HierarchyExplorer nodes={nodes} publication={curriculum.publication} curriculum={id} nested />}
    </section>}
    {nodes.length > 0 && !sections.length && <HierarchyExplorer nodes={nodes} publication={curriculum.publication} curriculum={id} />}
    <section className="section"><div className="section-heading"><h2>Registros do currículo</h2>
      {Number(items.total) > items.data.length && <Link href={url('/buscar', fixed)}>Consultar todos os {format(items.total)} registros do currículo</Link>}</div>
      {items.data.length ? <div className="learning-list">{items.data.map(item =>
        <LearningCard key={item.id} item={item} publication={fixed.publication} query={fixed} />
      )}</div> : <Empty publication={fixed.publication}>O catálogo ainda não tem registros de aprendizagem deste currículo.</Empty>}
    </section>
    <Publication id={fixed.publication} />
  </>;
}
