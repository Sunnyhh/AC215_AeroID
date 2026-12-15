import type { ContributeClass } from '../api/types';

export interface IndexedClass extends ContributeClass {
  keys: string[];
}

/** Compare without spaces, hyphens, or capitals so "a330 300" finds "A330-300". */
export function normalizeQuery(input: string): string {
  return input.toLowerCase().replace(/[^a-z0-9]/g, '');
}

/**
 * Strip Airbus/Boeing engine & customer subcodes that map to a base class:
 *   A330-343 -> A330-300
 *   737-8AS  -> 737-800
 *   A320-214 -> A320
 */
export function expandAircraftQuery(normalized: string): string[] {
  const out = [normalized];
  const airbus = normalized.match(/^a?(3[0-9]{2})([0-9])[0-9a-z]{2}$/);
  if (airbus) {
    const [, family, series] = airbus;
    out.push(['318', '319', '320', '321'].includes(family) ? `a${family}` : `a${family}${series}00`);
  }
  const boeing = normalized.match(/^b?(7[0-9]7)([0-9])[0-9a-z]{2}$/);
  if (boeing) {
    const [, family, series] = boeing;
    out.push(`${family}${series}00`);
  }
  return out;
}

export function indexClasses(classes: ContributeClass[]): IndexedClass[] {
  return classes.map((entry) => ({
    ...entry,
    keys: [entry.label, entry.variant, entry.family, ...entry.aliases].map(normalizeQuery),
  }));
}

export function searchClasses(classes: IndexedClass[], text: string): IndexedClass[] {
  const q = normalizeQuery(text);
  if (!q) return classes;
  const queries = expandAircraftQuery(q);
  const scored: Array<[number, IndexedClass]> = [];

  for (const entry of classes) {
    let best = Number.POSITIVE_INFINITY;
    queries.forEach((query, index) => {
      for (const key of entry.keys) {
        const score =
          key === query ? 0 : key.startsWith(query) ? 1 : key.includes(query) ? 2 : Number.POSITIVE_INFINITY;
        best = Math.min(best, score + index * 0.5);
      }
    });
    if (best < Number.POSITIVE_INFINITY) {
      scored.push([best, entry]);
    }
  }
  return scored.sort((a, b) => a[0] - b[0]).map(([, entry]) => entry);
}

export function findExactUniqueMatch(classes: IndexedClass[], text: string): IndexedClass | null {
  const q = normalizeQuery(text);
  if (!q) return null;
  const matches = classes.filter((entry) => entry.keys.includes(q));
  return matches.length === 1 ? matches[0] : null;
}
