import styles from './charts.module.css';

export function AnalysisLoadingNotice({ children }: { children: string }) {
  return <p className={styles.loadingNotice} role="status">{children}</p>;
}

export function AnalysisChartsSkeleton() {
  return <div className={styles.skeleton}>
    <AnalysisLoadingNotice>Carregando os gráficos…</AnalysisLoadingNotice>
    <div className={styles.charts} aria-hidden="true">
      {['Distribuição curricular', 'Registros por UF'].map(title => <div className={styles.panel} key={title}>
        <h3>{title}</h3>
        <div className={styles.skeletonBars}>
          <span /><span /><span /><span />
        </div>
      </div>)}
    </div>
  </div>;
}

export function AnalysisMatrixSkeleton({ label = 'Carregando a comparação da BNCC…' }: { label?: string }) {
  return <div className={styles.skeleton}>
    <AnalysisLoadingNotice>{label}</AnalysisLoadingNotice>
    <div className={styles.skeletonMatrix} aria-hidden="true" />
  </div>;
}
