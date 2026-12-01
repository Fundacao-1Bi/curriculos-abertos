'use client';

import { useState } from 'react';

export function TextDifference({ left, right }: { left: string; right: string }) {
  const first = left.split(/(\s+)/);
  const second = right.split(/(\s+)/);
  let start = 0;
  while (start < first.length && start < second.length && first[start] === second[start]) start++;
  let end = 0;
  while (end < first.length - start && end < second.length - start && first[first.length - 1 - end] === second[second.length - 1 - end]) end++;
  const prefix = first.slice(0, start).join('');
  const removed = first.slice(start, first.length - end).join('');
  const added = second.slice(start, second.length - end).join('');
  const suffix = end ? first.slice(first.length - end).join('') : '';

  return <div className="text-diff">
    <p className="muted">{removed || added ? 'O trecho riscado pertence ao primeiro texto. O sublinhado pertence ao segundo.' : 'Os dois textos têm a mesma redação.'}</p>
    <p className="official-text">
      {prefix}
      {removed && <><span className="sr-only">No primeiro texto, </span><del>{removed}</del>{' '}</>}
      {added && <><span className="sr-only">No segundo texto, </span><ins>{added}</ins></>}
      {suffix}
    </p>
  </div>;
}

interface ComparisonText { id: string; uf: string; code: string | null; text: string }

export function TextDiffPicker({ items }: { items: ComparisonText[] }) {
  const [pair, setPair] = useState<[string, string] | null>(null);
  const [error, setError] = useState('');
  const first = items.find(item => item.id === pair?.[0]);
  const second = items.find(item => item.id === pair?.[1]);
  return <>
    <form className="compare-controls" onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const left = String(data.get('left'));
      const right = String(data.get('right'));
      if (left === right) {
        setPair(null);
        setError('Escolha dois textos diferentes.');
        return;
      }
      setError('');
      setPair([left, right]);
    }}>
      {['left', 'right'].map((name, index) => <label key={name}>{index === 0 ? 'Primeiro texto' : 'Segundo texto'}
        <select name={name} defaultValue="" required>
          <option value="">Escolha um texto</option>
          {items.map(item => <option key={item.id} value={item.id}>
            {item.uf} · {item.code ?? 'Sem código'} · {item.text.slice(0, 95)}{item.text.length > 95 && '…'}
          </option>)}
        </select>
      </label>)}
      <div className="filter-actions"><button type="submit">Destacar diferenças</button></div>
    </form>
    {error && <p role="alert">{error}</p>}
    <div aria-live="polite">{first && second && <section className="section">
      <h3>{first.uf} · {first.code ?? 'Sem código'} / {second.uf} · {second.code ?? 'Sem código'}</h3>
      <TextDifference left={first.text} right={second.text} />
    </section>}</div>
  </>;
}
