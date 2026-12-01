'use client';

export default function ErrorPage({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return <div className="error-message" role="alert">
    <h1>Consulta indisponível</h1>
    <p>O catálogo não pôde ser carregado. Tente novamente em instantes.</p>
    <button onClick={reset}>Tentar novamente</button>
  </div>;
}
