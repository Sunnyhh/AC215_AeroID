import { useCallback, useState } from 'react';
import type { HistoryItem } from '../api/types';

const STORAGE_KEY = 'aeroid_history_v2';
const MAX_ITEMS = 12;

function isValidEntry(value: unknown): value is HistoryItem {
  if (!value || typeof value !== 'object') return false;
  const item = value as Partial<HistoryItem>;
  return (
    typeof item.id === 'string' &&
    typeof item.filename === 'string' &&
    Boolean(item.response) &&
    item.response?.schema_version === 2 &&
    Boolean(item.response?.final?.aircraft_type)
  );
}

function readHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter(isValidEntry) : [];
  } catch {
    return [];
  }
}

function writeHistory(items: HistoryItem[]): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {
    // Private browsing or quota full — keep in-memory history.
  }
}

export function useSessionHistory() {
  const [items, setItems] = useState<HistoryItem[]>(() => readHistory());

  const addEntry = useCallback((entry: HistoryItem) => {
    setItems((prev) => {
      const next = [entry, ...prev].slice(0, MAX_ITEMS);
      writeHistory(next);
      return next;
    });
  }, []);

  const clearHistory = useCallback(() => {
    setItems([]);
    try {
      localStorage.removeItem(STORAGE_KEY);
    } catch {
      // ignore
    }
  }, []);

  return { items, addEntry, clearHistory };
}
