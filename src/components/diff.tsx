'use client';

import { useEffect, useRef, useState } from 'react';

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
  const [leftId, setLeftId] = useState(items[0]?.id ?? '');
  const left = items.find(item => item.id === leftId);
  const otherItems = items.filter(item => item.uf !== left?.uf);
  const [rightId, setRightId] = useState(() => otherItems[0]?.id ?? '');
  const right = otherItems.find(item => item.id === rightId) ?? otherItems[0];
  const [showDiff, setShowDiff] = useState(false);
  const resultHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (showDiff) resultHeading.current?.focus();
  }, [showDiff]);

  function options(choices: ComparisonText[]) {
    return choices.map(item => <option key={item.id} value={item.id}>
      {item.uf} · {item.code ?? 'Sem código'} · {item.text.slice(0, 75)}{item.text.length > 75 && '…'}
    </option>);
  }

  return <>
    <form className="compare-controls" onSubmit={event => {
      event.preventDefault();
      if (showDiff) resultHeading.current?.focus();
      else setShowDiff(true);
    }}>
      <label>Primeiro texto
        <select value={leftId} onChange={event => {
          setLeftId(event.target.value);
          setShowDiff(false);
        }}>
          {options(items)}
        </select>
      </label>
      <label>Segundo texto
        <select value={right?.id ?? ''} onChange={event => {
          setRightId(event.target.value);
          setShowDiff(false);
        }}>
          {options(otherItems)}
        </select>
      </label>
      <div className="filter-actions"><button type="submit" disabled={!left || !right}>Destacar diferenças</button></div>
    </form>
    {showDiff && left && right && <section className="section">
      <h4 ref={resultHeading} tabIndex={-1}>Comparação entre {left.uf} · {left.code ?? 'Sem código'} e {right.uf} · {right.code ?? 'Sem código'}</h4>
      <TextDifference left={left.text} right={right.text} />
    </section>}
  </>;
}
