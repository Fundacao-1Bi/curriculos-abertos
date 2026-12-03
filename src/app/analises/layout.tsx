import type { ReactNode } from 'react';
import { AnalysisNavigation } from './analysis-navigation';

export default function AnalysesLayout({ children }: { children: ReactNode }) {
  return <AnalysisNavigation>{children}</AnalysisNavigation>;
}
