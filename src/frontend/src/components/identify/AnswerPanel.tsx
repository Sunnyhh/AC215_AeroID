import { useState } from 'react';
import { submitFeedback } from '../../api/client';
import type { ContributeClass, PredictResponse, StepSource } from '../../api/types';
import { indexClasses } from '../../lib/taxonomySearch';
import { TaxonomyCombobox } from '../contribute/TaxonomyCombobox';
import type { AircraftTypeTarget } from '../drawers/AircraftTypeDrawer';

interface AnswerPanelProps {
  result: PredictResponse;
  catalogClasses: ContributeClass[];
  onOpenAircraftType: (target: AircraftTypeTarget) => void;
  onOpenCatalog: () => void;
  onOpenDetails: () => void;
}

function sourceTag(source: StepSource | null | undefined, isDemo: boolean): string | null {
  if (!source) return null;
  if (source === 'both') return isDemo ? 'photo + demo' : 'photo + registry';
  if (source === 'registry') return isDemo ? 'demo data' : 'registry';
  return 'photo';
}

/**
 * Seek-inspired taxonomic depth meter: Manufacturer / Family / Variant.
 * Deduplicates Family & Variant when identical (e.g., Airbus / A380) and marks
 * whether each check came from the photo, demo/live registry, or both.
 */
function TaxonomyMeter({ result }: { result: PredictResponse }) {
  const { final, registry } = result;
  const isDemo = Boolean(registry.is_demo);
  const sources = final.step_sources;

  const reachedMfr = Boolean(final.manufacturer) && !final.is_uncertain;
  const reachedFam = Boolean(final.family || final.variant) && !final.is_uncertain;
  const reachedVar = final.answer_kind === 'variant' && Boolean(final.variant) && !final.is_uncertain;

  const duplicateFamilyVariant =
    reachedFam && reachedVar && final.family === final.variant;

  const steps: Array<{
    role: string;
    value: string;
    reached: boolean;
    source: string | null;
  }> = [
    {
      role: 'Manufacturer',
      value: reachedMfr ? final.manufacturer! : 'Manufacturer',
      reached: reachedMfr,
      source: reachedMfr ? sourceTag(sources?.manufacturer ?? 'photo', isDemo) : null,
    },
    ...(duplicateFamilyVariant
      ? [
          {
            role: 'Variant',
            value: final.variant!,
            reached: true,
            source: sourceTag(sources?.variant ?? 'photo', isDemo),
          },
        ]
      : [
          {
            role: 'Family',
            value: reachedFam ? (final.family ?? final.variant!) : 'Family',
            reached: reachedFam,
            source: reachedFam ? sourceTag(sources?.family ?? 'photo', isDemo) : null,
          },
          {
            role: 'Variant',
            value: reachedVar ? final.variant! : 'Variant',
            reached: reachedVar,
            source: reachedVar ? sourceTag(sources?.variant ?? 'photo', isDemo) : null,
          },
        ]),
  ];

  // Summarize shared evidence source cleanly on one muted note instead of repeating 3x
  const reachedSources = steps.filter((s) => s.reached && s.source).map((s) => s.source!);
  const allSameSource =
    reachedSources.length > 0 && reachedSources.every((s) => s === reachedSources[0]);

  return (
    <div className="mt-2.5 space-y-1">
      <ol
        aria-label="Identification depth: manufacturer, family, variant"
        className="flex flex-wrap items-center gap-x-2 gap-y-1.5 text-xs"
      >
        {steps.map((step, index) => (
          <li key={step.role} className="inline-flex items-center gap-1.5">
            {index > 0 && <span aria-hidden="true" className="text-rule-strong">/</span>}
            <span
              className={`inline-flex h-4 w-4 items-center justify-center rounded-full text-[10px] font-semibold ${
                step.reached
                  ? 'bg-accent text-white'
                  : 'border border-dashed border-ink-muted text-ink-muted'
              }`}
            >
              {step.reached ? '✓' : '?'}
            </span>
            <span className={step.reached ? 'font-medium text-ink' : 'text-ink-muted'}>
              {step.value}
            </span>
            {step.reached && step.source && !allSameSource && (
              <span className="text-[11px] text-ink-muted">({step.source})</span>
            )}
          </li>
        ))}
      </ol>
      {allSameSource && (
        <p className="text-[11px] text-ink-muted">
          Matched from {reachedSources[0]}
        </p>
      )}
    </div>
  );
}

export function AnswerPanel({
  result,
  catalogClasses,
  onOpenAircraftType,
  onOpenCatalog,
  onOpenDetails,
}: AnswerPanelProps) {
  const { final, vit, ocr, registry } = result;
  const [confirmedLabel, setConfirmedLabel] = useState<string | null>(null);
  const [pickingOther, setPickingOther] = useState(false);
  const [submittingFeedback, setSubmittingFeedback] = useState(false);
  const [feedbackError, setFeedbackError] = useState('');
  const [correctVariant, setCorrectVariant] = useState<string | null>(null);
  const [typeText, setTypeText] = useState('');
  const [otherText, setOtherText] = useState('');

  const indexedClasses = indexClasses(catalogClasses);

  const isDemoRegistry = Boolean(registry.is_demo || registry.status === 'stub');
  const hasRegistryRecord =
    (registry.status === 'ok' || registry.status === 'stub') && Boolean(registry.aircraft_type);
  const isConflict = final.answer_kind === 'conflict' || Boolean(final.has_conflict);
  const isRegistryLed = hasRegistryRecord && !isConflict && final.decided_by === 'registry';
  const activeRegistration =
    registry.registration || result.user_registration || ocr.registration || null;

  // Single unified list of visual candidates
  const visualRows = vit.top_k.filter((c, i) => i === 0 || c.confidence >= 0.04).slice(0, 4);

  const agreementLabel = (() => {
    if (!registry.agreement) return null;
    if (registry.agreement === 'variant') {
      return { text: 'Matches photo', tone: 'text-emerald-700' };
    }
    if (registry.agreement === 'family') {
      return { text: 'Same family as photo', tone: 'text-emerald-700' };
    }
    if (registry.agreement === 'not_in_model') {
      return { text: 'Not in the 100-class model', tone: 'text-amber-700' };
    }
    return { text: 'Disagrees with photo', tone: 'text-red-700' };
  })();

  const confirmChoice = async (variant: string, label: string, isMatchToFinal: boolean) => {
    setSubmittingFeedback(true);
    setFeedbackError('');
    try {
      await submitFeedback({
        requestId: result.request_id,
        verdict: isMatchToFinal ? 'correct' : 'wrong',
        predictedType: final.aircraft_type,
        correctVariant: isMatchToFinal ? undefined : variant,
      });
      setConfirmedLabel(label);
      setPickingOther(false);
    } catch {
      setFeedbackError('Could not save confirmation right now.');
    } finally {
      setSubmittingFeedback(false);
    }
  };

  const submitCustomCorrection = async () => {
    const chosen =
      correctVariant === 'other'
        ? otherText.trim()
        : correctVariant || typeText.trim();
    if (!chosen) return;
    await confirmChoice(chosen, typeText.trim() || chosen, false);
  };

  const aboutTarget: AircraftTypeTarget | null =
    !final.is_uncertain && (final.variant || final.family)
      ? {
          variant: final.answer_kind === 'variant' ? final.variant : null,
          family: final.family,
        }
      : null;

  return (
    <div className="divide-y divide-rule">
      {/* 1. Primary Answer — airframe-first on corroborated/out-of-model match, conflict callout on mismatch */}
      <section aria-label="Identification result" className="pb-5">
        {/* The registration itself is shown once, in the Registration section below. */}
        {isRegistryLed && (registry.operator || isDemoRegistry) && (
          <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
            {registry.operator && (
              <span className="font-medium text-ink-secondary">{registry.operator}</span>
            )}
            {isDemoRegistry && (
              <span className="rounded border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-800">
                Demo data
              </span>
            )}
          </div>
        )}

        <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-[32px] sm:leading-[1.16]">
          {final.aircraft_type}
        </h1>

        <TaxonomyMeter result={result} />

        <p className="mt-3 text-[15px] leading-relaxed text-ink-secondary">{final.reasoning}</p>

        {/* Explicit side-by-side comparison when registration and photo conflict */}
        {isConflict && hasRegistryRecord && (
          <div
            role="status"
            className="mt-3.5 space-y-2 rounded-lg border border-amber-300 bg-amber-50/70 px-3.5 py-3 text-sm"
          >
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-ink-muted">Photo looks closest to</span>
              <span className="font-medium text-ink">{vit.label}</span>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <span className="text-ink-muted">
                {isDemoRegistry ? 'Demo data' : 'Registry'} ({activeRegistration})
              </span>
              <span className="font-medium text-ink">
                {registry.aircraft_type}
                {registry.operator ? ` · ${registry.operator}` : ''}
              </span>
            </div>
          </div>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          {aboutTarget && (
            <button
              type="button"
              onClick={() => onOpenAircraftType(aboutTarget)}
              className="font-medium text-accent hover:underline"
            >
              About the {final.aircraft_type} →
            </button>
          )}
          {isRegistryLed && final.variant && !confirmedLabel && (
            <button
              type="button"
              disabled={submittingFeedback}
              onClick={() => confirmChoice(final.variant!, final.aircraft_type, true)}
              className="rounded border border-accent/40 bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent hover:border-accent disabled:opacity-50"
            >
              Confirm {final.aircraft_type}
            </button>
          )}
          {final.is_uncertain && !isConflict && (
            <button
              type="button"
              onClick={onOpenCatalog}
              className="font-medium text-accent hover:underline"
            >
              See the 100 supported aircraft →
            </button>
          )}
        </div>
      </section>

      {/* 2. Registration evidence: what was read off the photo, and what the registry says about it */}
      {activeRegistration && (
        <section aria-label="Registration" className="space-y-2.5 py-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium text-ink-muted">Registration read from the photo</span>
            <span className="rounded-md bg-navy px-3 py-1 font-mono text-lg tracking-wider text-signal">
              {activeRegistration}
            </span>
          </div>
          {hasRegistryRecord && !isConflict && (
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="text-ink-muted">
                {isDemoRegistry ? 'Demo registry record' : 'Registry record'}:{' '}
                <strong className="font-medium text-ink">{registry.aircraft_type}</strong>
                {registry.operator ? ` · ${registry.operator}` : ''}
              </span>
              {agreementLabel && (
                <span className={`font-medium ${agreementLabel.tone}`}>{agreementLabel.text}</span>
              )}
            </div>
          )}
          {registry.status === 'no_match' && (
            <p className="text-sm text-ink-muted">
              Not in the registry, so the answer comes from the photo alone.
            </p>
          )}
          {ocr.detail && ocr.status === 'ok' && (
            <p className="text-xs text-ink-muted">{ocr.detail}</p>
          )}
        </section>
      )}

      {/* 3. Single Unified Visual Matches List + Tap to Confirm */}
      <section aria-label="Visual matches" className="py-5">
        {visualRows.length > 0 && (vit.status === 'ok' || vit.status === 'stub') && (
          <div>
            <div className="flex items-baseline justify-between gap-2">
              <h2 className="text-sm font-medium text-ink-muted">Visual matches</h2>
              {confirmedLabel && (
                <span className="text-xs font-medium text-emerald-700">
                  Confirmed: {confirmedLabel}
                </span>
              )}
            </div>
            <ul className="mt-2.5 space-y-2.5">
              {visualRows.map((cand, index) => {
                const widthPct = Math.max(3, Math.round(cand.confidence * 100));
                const isLead = index === 0;
                const isFinalVariant =
                  final.answer_kind === 'variant' && final.variant === cand.variant;
                return (
                  <li key={`${cand.variant}-${index}`} className="space-y-1">
                    <div className="flex items-center justify-between gap-2 text-[15px]">
                      <button
                        type="button"
                        onClick={() =>
                          onOpenAircraftType({ variant: cand.variant, family: cand.family })
                        }
                        className={`truncate text-left hover:underline ${
                          isLead ? 'font-medium text-ink' : 'text-ink-secondary'
                        }`}
                      >
                        {cand.label}
                      </button>
                      <div className="flex shrink-0 items-center gap-2.5">
                        <span className="text-sm tabular-nums text-ink-muted">
                          {Math.round(cand.confidence * 100)}%
                        </span>
                        {!confirmedLabel && (
                          <button
                            type="button"
                            disabled={submittingFeedback}
                            onClick={() => confirmChoice(cand.variant, cand.label, isFinalVariant)}
                            className="rounded border border-rule bg-surface px-2 py-0.5 text-xs font-medium text-ink-secondary hover:border-accent hover:text-accent disabled:opacity-50"
                          >
                            Confirm
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                      <div
                        style={{ width: `${widthPct}%` }}
                        className={`h-full rounded-full ${isLead ? 'bg-accent' : 'bg-rule-strong'}`}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>

            {!confirmedLabel && !pickingOther && (
              <div className="mt-3 text-xs">
                <button
                  type="button"
                  onClick={() => setPickingOther(true)}
                  className="font-medium text-ink-muted hover:text-ink hover:underline"
                >
                  None of these? Pick the right aircraft
                </button>
              </div>
            )}

            {pickingOther && !confirmedLabel && (
              <div className="mt-3 space-y-2.5 rounded-lg border border-rule bg-surface p-3">
                <p className="text-xs font-medium text-ink">Select the actual aircraft</p>
                <TaxonomyCombobox
                  classes={indexedClasses}
                  otherValue="other"
                  selectedVariant={correctVariant}
                  displayText={typeText}
                  otherText={otherText}
                  onSelect={(v, label) => {
                    setCorrectVariant(v);
                    setTypeText(label);
                  }}
                  onOtherTextChange={setOtherText}
                />
                {feedbackError && <p className="text-xs text-red-700">{feedbackError}</p>}
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    disabled={submittingFeedback}
                    onClick={submitCustomCorrection}
                    className="rounded-md bg-accent px-3 py-1.5 text-xs font-medium text-white hover:bg-accent-hover disabled:opacity-50"
                  >
                    Save selection
                  </button>
                  <button
                    type="button"
                    onClick={() => setPickingOther(false)}
                    className="text-xs text-ink-muted hover:text-ink"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
            {feedbackError && !pickingOther && (
              <p className="mt-2 text-xs text-red-700">{feedbackError}</p>
            )}
          </div>
        )}
      </section>

      {/* 4. Quiet Footer link to Technical Details */}
      <div className="flex items-center justify-between pt-4 text-sm">
        <span className="text-xs text-ink-muted">
          {confirmedLabel ? 'Saved to feedback log.' : 'Tap Confirm on the right match.'}
        </span>
        <button
          type="button"
          onClick={onOpenDetails}
          className="text-ink-muted hover:text-ink hover:underline"
        >
          Technical details
        </button>
      </div>
    </div>
  );
}
