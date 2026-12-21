/** Tables and lists shared by both tabs. */

import type { Assumption } from './api';
import { assumptionValue } from './format';

export function fillTable(table: HTMLTableElement, head: string[], rows: string[][]): void {
  table.replaceChildren();
  const headRow = table.createTHead().insertRow();
  for (const text of head) {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = text;
    headRow.append(cell);
  }
  const body = table.createTBody();
  for (const [first, ...rest] of rows) {
    const row = body.insertRow();
    const name = document.createElement('th');
    name.scope = 'row';
    name.textContent = first ?? '';
    row.append(name);
    for (const text of rest) row.insertCell().textContent = text;
  }
}

export function fillAssumptions(list: HTMLElement, assumptions: Assumption[]): void {
  list.replaceChildren(
    ...assumptions.map((item) => {
      const row = document.createElement('div');
      const term = document.createElement('dt');
      term.textContent = item.label;
      const value = document.createElement('dd');
      value.textContent = assumptionValue(item);
      const note = document.createElement('dd');
      note.className = 'source';
      note.textContent = item.source;
      row.append(term, value, note);
      return row;
    }),
  );
}
