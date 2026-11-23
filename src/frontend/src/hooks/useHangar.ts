import { useCallback, useState } from 'react';
import type { PredictResponse } from '../api/types';
import { cardForVariant, type AircraftCard } from '../data/cards';

/** What is remembered about a collected card. */
export interface CollectedCard {
  unlockedAt: string; // ISO date and time
  variant: string; // the exact variant that earned it, e.g. "767-300ER"
  registration: string | null; // the registration read off that photo, if any
}

export type Collection = Record<string, CollectedCard>;

const STORAGE_KEY = 'aeroid_hangar_v1';

function readCollection(): Collection {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '{}');
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? (parsed as Collection) : {};
  } catch {
    return {};
  }
}

function writeCollection(collection: Collection): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(collection));
  } catch {
    // Private browsing or storage full: the collection then lasts until the page is closed.
  }
}

/**
 * The card an identification earns, or null.
 *
 * A card is only given for an answer the app stands behind, so a wrong guess does not
 * hand out a wrong card: it must name a specific variant, without a conflict, and be
 * decided by the registry, by the classifier (which only names a variant when it is
 * confident), or by the LLM with more than low confidence. Sample answers earn nothing.
 */
export function cardEarnedBy(response: PredictResponse): AircraftCard | null {
  const { final } = response;
  if (response.is_stub || final.answer_kind !== 'variant' || final.is_uncertain || final.has_conflict) {
    return null;
  }
  if (final.decided_by === 'llm' && final.confidence_label === 'low') return null;
  return cardForVariant(final.variant);
}

/**
 * The visitor's card collection, kept in this browser (no account needed). It does not
 * follow them to another device.
 */
export function useHangar() {
  const [collection, setCollection] = useState<Collection>(() => readCollection());

  /** Add the card an identification earned. Returns the card and whether it is new. */
  const collect = useCallback((response: PredictResponse): { card: AircraftCard; isNew: boolean } | null => {
    const card = cardEarnedBy(response);
    if (!card || !response.final.variant) return null;
    const current = readCollection();
    if (current[card.id]) return { card, isNew: false };
    const next: Collection = {
      ...current,
      [card.id]: {
        unlockedAt: new Date().toISOString(),
        variant: response.final.variant,
        registration: response.ocr.registration ?? response.registry.registration ?? null,
      },
    };
    writeCollection(next);
    setCollection(next);
    return { card, isNew: true };
  }, []);

  const clear = useCallback(() => {
    writeCollection({});
    setCollection({});
  }, []);

  return { collection, collect, clear };
}
