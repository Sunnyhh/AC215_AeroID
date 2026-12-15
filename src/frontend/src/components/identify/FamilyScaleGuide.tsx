import { useState } from 'react';
import {
  GUIDE_SOURCE_NOTE,
  getFamilyGuide,
  selectRelevantVariants,
} from '../../data/familyGuides';
import type { AircraftTypeTarget } from '../drawers/AircraftTypeDrawer';
import { FuselageScaleBar } from './FuselageScaleBar';

interface FamilyScaleGuideProps {
  family: string | null | undefined;
  candidateVariants: string[];
  /** The variant the app settled on, if it named one; it gets a 'this aircraft' tag. */
  identifiedVariant?: string | null;
  onOpenAircraftType: (target: AircraftTypeTarget) => void;
}

/**
 * To-scale fuselage length and exit comparison placed beneath the hero photograph
 * in the left column whenever the answer belongs to a family that has a guide.
 */
export function FamilyScaleGuide({
  family,
  candidateVariants,
  identifiedVariant = null,
  onOpenAircraftType,
}: FamilyScaleGuideProps) {
  const [showAll, setShowAll] = useState(false);
  const guide = getFamilyGuide(family);
  if (!guide) return null;

  const maxLengthM = Math.max(...guide.variants.map((v) => v.lengthM));
  const candidateSet = new Set(candidateVariants);
  const visibleRows = showAll
    ? guide.variants
    : selectRelevantVariants(guide, candidateVariants);

  return (
    <section
      aria-label="How to tell family variants apart"
      className="border-t border-rule pt-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="text-sm font-medium text-ink">
            {guide.title} — to scale
          </h2>
          <p className="text-xs text-ink-muted">
            White bars mark full doors; yellow notches mark overwing exits.
          </p>
        </div>

        {guide.variants.length > visibleRows.length && !showAll && (
          <button
            type="button"
            onClick={() => setShowAll(true)}
            className="text-xs font-medium text-accent hover:underline"
          >
            Show all {guide.variants.length}
          </button>
        )}
        {showAll && guide.variants.length > 4 && (
          <button
            type="button"
            onClick={() => setShowAll(false)}
            className="text-xs font-medium text-ink-muted hover:text-ink"
          >
            Show fewer
          </button>
        )}
      </div>

      <ul className="mt-3 grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
        {visibleRows.map((row) => {
          const isContender = candidateSet.has(row.variant);
          return (
            <li key={row.variant} className="space-y-1">
              <div className="flex items-baseline justify-between gap-2">
                <button
                  type="button"
                  onClick={() => onOpenAircraftType({ variant: row.variant, family })}
                  className={`font-mono text-[13px] hover:underline ${
                    isContender ? 'font-semibold text-ink' : 'font-medium text-ink-muted'
                  }`}
                >
                  {row.variant}
                </button>
                {identifiedVariant === row.variant && (
                  <span className="mr-auto rounded-full bg-signal px-2 py-px text-[11px] font-semibold text-navy">
                    this aircraft
                  </span>
                )}
                <span className="tabular-nums text-xs text-ink-muted">{row.lengthLabel}</span>
              </div>
              <FuselageScaleBar
                cue={row}
                maxLengthM={maxLengthM}
                highlighted={isContender}
              />
              <p className="text-xs leading-snug text-ink-secondary">{row.cue}</p>
            </li>
          );
        })}
      </ul>

      <p className="mt-3 text-[11px] text-ink-muted">{GUIDE_SOURCE_NOTE}</p>
    </section>
  );
}
