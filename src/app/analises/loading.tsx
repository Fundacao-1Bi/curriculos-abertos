import { AnalysisChartsSkeleton, AnalysisMatrixSkeleton } from './analysis-skeleton';

export default function AnalysesLoading() {
  return <>
    <header className="page-heading">
      <h1>Dados do catálogo</h1>
      <p className="lead">Consulte a distribuição dos registros curriculares e os vínculos com a BNCC.</p>
    </header>
    <section className="section" aria-label="Distribuição dos registros">
      <AnalysisChartsSkeleton />
    </section>
    <section className="section" aria-labelledby="bncc">
      <div className="section-heading"><h2 id="bncc">A BNCC nos currículos</h2></div>
      <AnalysisMatrixSkeleton />
    </section>
  </>;
}
