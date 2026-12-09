import Link from 'next/link';

export const metadata = { title: 'Página não encontrada' };

export default function NotFound() {
  return <div className="error-message">
    <h1>Página não encontrada</h1>
    <p>Procure a aprendizagem pelo código ou por um trecho do texto.</p>
    <Link className="button" href="/buscar">Buscar aprendizagens</Link>
  </div>;
}
