/** The two result tabs. The chosen one is kept in the address, so it can be bookmarked. */

import { byId } from './dom';

export const TABS = ['plan', 'forecast'] as const;
export type Tab = (typeof TABS)[number];

export function tabFromAddress(): Tab {
  return location.hash === '#forecast' ? 'forecast' : 'plan';
}

export function createTabs(onSelect: (tab: Tab) => void): void {
  const select = (tab: Tab) => {
    for (const name of TABS) {
      const button = byId(`tab-${name}`);
      button.setAttribute('aria-selected', `${name === tab}`);
      // Only the selected tab is in the Tab order; the arrow keys move between them.
      button.tabIndex = name === tab ? 0 : -1;
    }
    history.replaceState(null, '', tab === 'plan' ? location.pathname : `#${tab}`);
    onSelect(tab);
  };

  TABS.forEach((tab, index) => {
    const button = byId(`tab-${tab}`);
    button.addEventListener('click', () => select(tab));
    button.addEventListener('keydown', (event) => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
      if (!step) return;
      const next = TABS[(index + step + TABS.length) % TABS.length] ?? 'plan';
      byId(`tab-${next}`).focus();
      select(next);
    });
  });
  select(tabFromAddress());
}
