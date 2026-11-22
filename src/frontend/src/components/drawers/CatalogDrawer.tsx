import { useMemo, useState } from 'react';
import { X } from 'lucide-react';
import type { CatalogResponse } from '../../api/types';
import { useDrawerA11y } from '../../hooks/useDrawerA11y';
import { normalizeQuery } from '../../lib/taxonomySearch';

interface CatalogDrawerProps {
  open: boolean;
  catalog: CatalogResponse | null;
  loading: boolean;
  onClose: () => void;
  onSelectAircraft?: (variant: string, family: string) => void;
  onGoContribute: () => void;
}

type FilterMode = 'all' | 'supported' | 'upcoming';

export function CatalogDrawer({
  open,
  catalog,
  loading,
  onClose,
  onSelectAircraft,
  onGoContribute,
}: CatalogDrawerProps) {
  const panelRef = useDrawerA11y(open, onClose);
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<FilterMode>('all');
  const [manufacturer, setManufacturer] = useState('all');

  const filtered = useMemo(() => {
    if (!catalog) return [];
    const q = normalizeQuery(query);
    return catalog.classes.filter((entry) => {
      if (filter === 'supported' && !entry.in_model) return false;
      if (filter === 'upcoming' && entry.in_model) return false;
      if (manufacturer !== 'all' && entry.manufacturer !== manufacturer) return false;
      if (!q) return true;
      const haystack = [entry.label, entry.variant, entry.family, entry.manufacturer, ...entry.aliases]
        .map(normalizeQuery);
      return haystack.some((h) => h.includes(q));
    });
  }, [catalog, filter, manufacturer, query]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
      <div className="fixed inset-0" aria-hidden="true" onClick={onClose} />

      <aside
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label="Supported aircraft catalog"
        className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-rule bg-surface shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-4 border-b border-rule px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-ink">Supported aircraft</h2>
            {catalog && (
              <p className="mt-0.5 text-sm text-ink-muted">
                {catalog.supported_count} recognized by the current model · {catalog.upcoming_count}{' '}
                collecting photos for future training
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close catalog"
            className="rounded-md p-1 text-ink-muted hover:bg-subtle hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-3 border-b border-rule bg-canvas px-6 py-4">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by model or ICAO code (e.g. B738, A350, 787)"
            className="h-10 w-full rounded-md border border-rule-strong bg-surface px-3 text-[15px] text-ink placeholder:text-ink-muted focus:border-accent focus:outline-none"
          />

          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <div className="flex items-center gap-1">
              {(
                [
                  ['all', `All (${catalog?.total_classes ?? 0})`],
                  ['supported', `Recognized (${catalog?.supported_count ?? 0})`],
                  ['upcoming', `Collecting (${catalog?.upcoming_count ?? 0})`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFilter(key)}
                  className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                    filter === key
                      ? 'bg-ink text-white'
                      : 'text-ink-secondary hover:bg-subtle hover:text-ink'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {catalog && (
              <select
                aria-label="Filter by manufacturer"
                value={manufacturer}
                onChange={(e) => setManufacturer(e.target.value)}
                className="h-8 rounded-md border border-rule-strong bg-surface px-2 text-sm text-ink-secondary focus:border-accent focus:outline-none"
              >
                <option value="all">All manufacturers</option>
                {catalog.manufacturers.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-2">
          {loading ? (
            <p className="py-8 text-sm text-ink-muted">Loading aircraft list…</p>
          ) : filtered.length === 0 ? (
            <p className="py-12 text-center text-sm text-ink-muted">
              No matching aircraft. Clear your filter or add photos under &ldquo;Other / not
              listed&rdquo;.
            </p>
          ) : (
            <ul className="divide-y divide-rule">
              {filtered.map((entry) => (
                <li key={entry.variant} className="flex items-center justify-between gap-4 py-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-baseline gap-2">
                      {onSelectAircraft ? (
                        <button
                          type="button"
                          onClick={() => {
                            onClose();
                            onSelectAircraft(entry.variant, entry.family);
                          }}
                          className="text-left text-[15px] font-medium text-ink hover:text-accent hover:underline"
                        >
                          {entry.label}
                        </button>
                      ) : (
                        <span className="text-[15px] font-medium text-ink">{entry.label}</span>
                      )}
                      {entry.aliases.length > 0 && (
                        <span className="font-mono text-[13px] text-ink-muted">
                          {entry.aliases.slice(0, 3).join(', ')}
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-ink-muted">
                      {entry.in_model ? 'Recognized by current model' : 'Collecting photos'}
                    </p>
                  </div>

                  {!entry.in_model && (
                    <button
                      type="button"
                      onClick={() => {
                        onClose();
                        onGoContribute();
                      }}
                      className="shrink-0 text-sm font-medium text-accent hover:underline"
                    >
                      Contribute
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>
    </div>
  );
}
