import { X } from 'lucide-react';
import type { HistoryItem } from '../../api/types';
import { useDrawerA11y } from '../../hooks/useDrawerA11y';

interface HistoryDrawerProps {
  open: boolean;
  items: HistoryItem[];
  onClose: () => void;
  onSelect: (item: HistoryItem) => void;
  onClear: () => void;
}

function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  } catch {
    return '';
  }
}

export function HistoryDrawer({ open, items, onClose, onSelect, onClear }: HistoryDrawerProps) {
  const panelRef = useDrawerA11y(open, onClose);
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
      <div className="fixed inset-0" aria-hidden="true" onClick={onClose} />

      <aside
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label="Recent identifications"
        className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-rule bg-surface shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-4 border-b border-rule px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-ink">History</h2>
            <p className="mt-0.5 text-sm text-ink-muted">
              Saved locally in this browser (up to 12 scans).
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close history"
            className="rounded-md p-1 text-ink-muted hover:bg-subtle hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-2">
          {items.length === 0 ? (
            <p className="py-12 text-center text-sm text-ink-muted">No recent identifications.</p>
          ) : (
            <ul className="divide-y divide-rule">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onSelect(item);
                      onClose();
                    }}
                    className="flex w-full items-center gap-3.5 py-3 text-left transition-colors hover:bg-canvas"
                  >
                    {item.thumbnailDataUrl ? (
                      <img
                        src={item.thumbnailDataUrl}
                        alt={item.filename}
                        className="h-14 w-20 shrink-0 rounded-md bg-neutral-900 object-cover"
                      />
                    ) : (
                      <div className="h-14 w-20 shrink-0 rounded-md bg-subtle" />
                    )}

                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[15px] font-medium text-ink">
                        {item.response.final.aircraft_type}
                      </p>
                      <p className="truncate text-sm text-ink-muted">
                        {item.filename} · {formatTime(item.timestamp)}
                      </p>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {items.length > 0 && (
          <div className="border-t border-rule px-6 py-3">
            <button
              type="button"
              onClick={onClear}
              className="text-sm font-medium text-ink-secondary hover:text-red-700"
            >
              Clear history
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
