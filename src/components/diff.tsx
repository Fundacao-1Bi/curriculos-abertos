'use client';

import { useEffect, useId, useRef, useState } from 'react';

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
      {removed && <><span className="sr-only">Início do trecho do primeiro texto. </span><del>{removed}</del><span className="sr-only">. Fim do trecho do primeiro texto.</span>{' '}</>}
      {added && <><span className="sr-only">Início do trecho do segundo texto. </span><ins>{added}</ins><span className="sr-only">. Fim do trecho do segundo texto.</span></>}
      {suffix}
    </p>
  </div>;
}

interface ComparisonText { id: string; uf: string; code: string | null; text: string }

export function TextDiffPicker({ items }: { items: ComparisonText[] }) {
  const [pair, setPair] = useState<[string, string] | null>(null);
  const [error, setError] = useState('');
  const errorId = useId();
  const secondSelect = useRef<HTMLSelectElement>(null);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (pair) resultHeading.current?.focus();
    else if (error) secondSelect.current?.focus();
  }, [pair, error]);
  const first = items.find(item => item.id === pair?.[0]);
  const second = items.find(item => item.id === pair?.[1]);
  return <>
    <form className="compare-controls" onChange={() => setError('')} onSubmit={event => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      const left = String(data.get('left'));
      const right = String(data.get('right'));
      if (left === right) {
        if (error) secondSelect.current?.focus();
        setPair(null);
        setError('Escolha dois textos diferentes.');
        return;
      }
      setError('');
      setPair([left, right]);
    }}>
      {['left', 'right'].map((name, index) => <label key={name}>{index === 0 ? 'Primeiro texto' : 'Segundo texto'}
        <select name={name} defaultValue="" required ref={index === 1 ? secondSelect : undefined}
          aria-invalid={index === 1 && error ? true : undefined}
          aria-describedby={index === 1 && error ? errorId : undefined}>
          <option value="">Escolha um texto</option>
          {items.map(item => <option key={item.id} value={item.id}>
            {item.uf} · {item.code ?? 'Sem código'} · {item.text.slice(0, 95)}{item.text.length > 95 && '…'}
          </option>)}
        </select>
      </label>)}
      <div className="filter-actions"><button type="submit">Destacar diferenças</button></div>
    </form>
    {error && <p id={errorId} role="alert">{error}</p>}
    {first && second && <section className="section">
      <h3 ref={resultHeading} tabIndex={-1}>Comparação entre {first.uf} · {first.code ?? 'Sem código'} e {second.uf} · {second.code ?? 'Sem código'}</h3>
      <TextDifference left={first.text} right={second.text} />
    </section>}
  </>;
}
