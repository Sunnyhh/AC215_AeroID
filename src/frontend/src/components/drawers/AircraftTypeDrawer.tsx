import { X } from 'lucide-react';
import type { CatalogEntry } from '../../api/types';
import { getFamilyGuide } from '../../data/familyGuides';
import { useDrawerA11y } from '../../hooks/useDrawerA11y';
import { FuselageScaleBar } from '../identify/FuselageScaleBar';

export interface AircraftTypeTarget {
  variant?: string | null;
  family?: string | null;
}

interface AircraftTypeDrawerProps {
  target: AircraftTypeTarget | null;
  classes: CatalogEntry[];
  onClose: () => void;
  onSelectVariant: (variant: string) => void;
  onGoContribute: () => void;
}

/**
 * Dedicated aircraft type / family reference sheet built from the live catalog
 * and manufacturer Airport Planning Manual guide data (gives every identification
 * result a destination, similar to Merlin's bird profile or Seek's species page).
 */
export function AircraftTypeDrawer({
  target,
  classes,
  onClose,
  onSelectVariant,
  onGoContribute,
}: AircraftTypeDrawerProps) {
  const open = Boolean(target);
  const panelRef = useDrawerA11y(open, onClose);
  if (!target) return null;

  const entry = target.variant
    ? classes.find((c) => c.variant === target.variant) ?? null
    : null;
  const familyName = entry?.family ?? target.family ?? null;
  const familyEntries = familyName
    ? classes.filter((c) => c.family === familyName)
    : entry
      ? [entry]
      : [];
  const manufacturer = entry?.manufacturer ?? familyEntries[0]?.manufacturer ?? null;
  const guide = getFamilyGuide(familyName);
  const maxLengthM = guide ? Math.max(...guide.variants.map((v) => v.lengthM)) : 1;

  const title = entry ? entry.label : guide ? guide.title : familyName ?? 'Aircraft profile';

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
      <div className="fixed inset-0" aria-hidden="true" onClick={onClose} />

      <aside
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={`Aircraft profile: ${title}`}
        className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-rule bg-surface shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-4 border-b border-rule px-6 py-4">
          <div>
            <p className="text-xs font-medium text-ink-muted">
              {[manufacturer, familyName && entry && familyName !== entry.variant ? familyName : null]
                .filter(Boolean)
                .join(' · ') || 'Aircraft reference'}
            </p>
            <h2 className="mt-0.5 text-xl font-semibold tracking-tight text-ink">{title}</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close aircraft profile"
            className="rounded-md p-1 text-ink-muted hover:bg-subtle hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5 text-sm">
          {/* Model coverage & ICAO codes */}
          {entry && (
            <section className="space-y-2">
              <h3 className="font-semibold text-ink">Model coverage</h3>
              <dl className="divide-y divide-rule border-y border-rule">
                <div className="flex justify-between gap-4 py-2">
                  <dt className="text-ink-muted">Visual model</dt>
                  <dd className={entry.in_model ? 'font-medium text-emerald-700' : 'font-medium text-amber-700'}>
                    {entry.in_model ? 'Recognized by current model' : 'Outside current 100-class model'}
                  </dd>
                </div>
                {entry.fgvc_variant && entry.fgvc_variant !== entry.variant && (
                  <div className="flex justify-between gap-4 py-2">
                    <dt className="text-ink-muted">Closest model class</dt>
                    <dd className="font-mono text-[13px] text-ink">{entry.fgvc_variant}</dd>
                  </div>
                )}
                {entry.aliases.length > 0 && (
                  <div className="flex justify-between gap-4 py-2">
                    <dt className="text-ink-muted">ICAO / common codes</dt>
                    <dd className="font-mono text-[13px] text-ink">{entry.aliases.join(', ')}</dd>
                  </div>
                )}
              </dl>

              {!entry.in_model && (
                <div className="rounded-lg border border-rule bg-canvas px-3.5 py-3 text-sm text-ink-secondary">
                  This type is not in the 2013 FGVC-Aircraft training set yet. Team contributors are
                  collecting labelled photos for the next model update.{' '}
                  <button
                    type="button"
                    onClick={() => {
                      onClose();
                      onGoContribute();
                    }}
                    className="font-medium text-accent hover:underline"
                  >
                    Contribute photos →
                  </button>
                </div>
              )}
            </section>
          )}

          {/* Scaled family comparison */}
          {guide && (
            <section className="space-y-3">
              <div>
                <h3 className="font-semibold text-ink">
                  {guide.title} — variants to scale
                </h3>
                <p className="mt-0.5 text-xs text-ink-muted">
                  White bars mark full doors; yellow notches mark overwing exits.
                </p>
              </div>

              <ul className="divide-y divide-rule border-y border-rule">
                {guide.variants.map((row) => {
                  const isCurrent = entry?.variant === row.variant;
                  return (
                    <li key={row.variant} className="py-3">
                      <div className="flex items-center justify-between gap-3">
                        <button
                          type="button"
                          onClick={() => onSelectVariant(row.variant)}
                          className={`font-mono text-[13px] hover:underline ${
                            isCurrent ? 'font-semibold text-accent' : 'font-medium text-ink'
                          }`}
                        >
                          {row.variant}
                        </button>
                        <span className="tabular-nums text-xs text-ink-muted">{row.lengthLabel}</span>
                      </div>
                      <div className="mt-1.5">
                        <FuselageScaleBar
                          cue={row}
                          maxLengthM={maxLengthM}
                          highlighted={isCurrent || !entry}
                        />
                      </div>
                      <p className="mt-1.5 text-sm leading-snug text-ink-secondary">{row.cue}</p>
                    </li>
                  );
                })}
              </ul>
              <p className="text-xs text-ink-muted">Source: {guide.sourceNote}</p>
            </section>
          )}

          {/* Sibling types in the broader 197-class catalog */}
          {familyEntries.length > 1 && (
            <section className="space-y-2">
              <h3 className="font-semibold text-ink">Related types in AeroID catalog</h3>
              <ul className="flex flex-wrap gap-2">
                {familyEntries.map((item) => (
                  <li key={item.variant}>
                    <button
                      type="button"
                      onClick={() => onSelectVariant(item.variant)}
                      className={`rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                        item.variant === entry?.variant
                          ? 'border-accent bg-accent text-white'
                          : 'border-rule bg-canvas text-ink-secondary hover:border-rule-strong hover:text-ink'
                      }`}
                    >
                      {item.variant}
                      {!item.in_model ? ' · not in model yet' : ''}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </aside>
    </div>
  );
}
