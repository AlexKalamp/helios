/**
 * A system as a link. It goes after the '#', the part of an address that browsers keep to
 * themselves, so the location never reaches a server's logs.
 */

import { complete, type Settings } from './settings';

/** Everything that counts in these settings, e.g. "latitude=35.34&longitude=25.13…". */
export function toLinkPart(settings: Settings): string {
  const { sizeMode, twoSides } = settings;
  const unused = new Set<string>(
    sizeMode === 'area' ? ['kwp', 'secondKwp'] : ['panelArea', 'secondPanelArea'],
  );
  const used = Object.entries(settings).filter(
    ([key]) => !unused.has(key) && (twoSides || !key.startsWith('second')),
  );
  return new URLSearchParams(used.map(([key, value]) => [key, `${value}`])).toString();
}

/** Returns null when the link is damaged. */
export function fromLinkPart(part: string, standard: Settings): Settings | null {
  const found: Record<string, unknown> = {};
  for (const [key, text] of new URLSearchParams(part)) {
    const kind = typeof standard[key as keyof Settings];
    // Number('') would be 0.
    if (kind === 'number') found[key] = text.trim() === '' ? NaN : Number(text);
    else if (kind === 'boolean') found[key] = text === 'true' || (text === 'false' ? false : text);
    else found[key] = text;
  }
  return complete(found, standard);
}

/** The system in an address, or null when it has none. */
export function linkPartOf(hash: string): string | null {
  const start = hash.indexOf('?');
  return start < 0 ? null : hash.slice(start + 1);
}

/** Tells whether the link went out, or has to be shown to be copied by hand. */
export async function sendLink(url: string): Promise<'shared' | 'copied' | 'failed'> {
  // On phones the share sheet is what people expect; on computers it is mostly in the way.
  if (matchMedia('(pointer: coarse)').matches && 'share' in navigator) {
    try {
      await navigator.share({ title: 'Helios', url });
      return 'shared';
    } catch (error) {
      // Closing the sheet is not a failure.
      if ((error as Error).name === 'AbortError') return 'shared';
    }
  }
  try {
    await navigator.clipboard.writeText(url);
    return 'copied';
  } catch {
    return 'failed';
  }
}
