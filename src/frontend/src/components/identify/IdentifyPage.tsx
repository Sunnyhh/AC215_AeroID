import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, predictAircraftStream } from '../../api/client';
import type {
  ContributeClass,
  HealthResponse,
  HistoryItem,
  PredictResponse,
} from '../../api/types';
import type { AircraftCard } from '../../data/cards';
import { createThumbnailDataUrl, formatBytes } from '../../lib/imageTools';
import type { AircraftTypeTarget } from '../drawers/AircraftTypeDrawer';
import type { AppRoute } from '../layout/TopBar';
import { AnswerPanel } from './AnswerPanel';
import { EvidenceCards, type StageProgress } from './EvidenceCards';
import { FamilyScaleGuide } from './FamilyScaleGuide';
import { IdentifyLanding } from './IdentifyLanding';

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
const MAX_BYTES = 10 * 1024 * 1024;

interface IdentifyPageProps {
  health: HealthResponse | null;
  catalogClasses: ContributeClass[];
  restoredEntry: HistoryItem | null;
  onClearRestored: () => void;
  onResultChange: (result: PredictResponse | null) => void;
  onPredictionComplete: (entry: HistoryItem) => void;
  onOpenAircraftType: (target: AircraftTypeTarget) => void;
  onOpenCatalog: () => void;
  onOpenDetails: () => void;
  onNavigate: (route: AppRoute) => void;
  /** The trading card the latest identification earned, if any. */
  earnedCard?: { requestId: string; card: AircraftCard; isNew: boolean } | null;
}

export function IdentifyPage({
  health,
  catalogClasses,
  restoredEntry,
  onClearRestored,
  onResultChange,
  onPredictionComplete,
  onOpenAircraftType,
  onOpenCatalog,
  onOpenDetails,
  onNavigate,
  earnedCard = null,
}: IdentifyPageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PredictResponse | null>(null);
  // The stages that have reported so far while a request is running.
  const [progress, setProgress] = useState<StageProgress>({});

  useEffect(() => {
    return () => {
      if (sourceUrl && sourceUrl.startsWith('blob:')) URL.revokeObjectURL(sourceUrl);
    };
  }, [sourceUrl]);

  const activeResult = restoredEntry ? restoredEntry.response : result;
  useEffect(() => {
    onResultChange(activeResult);
  }, [activeResult, onResultChange]);

  const runPrediction = useCallback(
    async (file: File, previewUrl: string) => {
      setLoading(true);
      setError(null);
      setProgress({});
      try {
        const prediction = await predictAircraftStream(file, file.name, (stage, data) =>
          setProgress((seen) => ({ ...seen, [stage]: data })),
        );
        setResult(prediction);

        const thumbUrl = await createThumbnailDataUrl(previewUrl);
        onPredictionComplete({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          timestamp: new Date().toISOString(),
          filename: prediction.filename,
          cropBox: null,
          thumbnailDataUrl: thumbUrl,
          response: prediction,
        });
      } catch (err) {
        if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError('Could not reach the AeroID backend API.');
        }
      } finally {
        setLoading(false);
      }
    },
    [onPredictionComplete],
  );

  const acceptFile = useCallback(
    (file: File) => {
      onClearRestored();
      setError(null);

      const lowerName = file.name.toLowerCase();
      if (lowerName.endsWith('.heic') || lowerName.endsWith('.heif') || file.type === 'image/heic') {
        setError('HEIC photos are not supported yet. Please convert or save as JPEG, PNG, or WebP.');
        return;
      }
      if (!ALLOWED_TYPES.has(file.type)) {
        setError('Please choose a JPEG, PNG, or WebP photograph.');
        return;
      }
      if (file.size === 0) {
        setError('The selected file is empty.');
        return;
      }
      if (file.size > MAX_BYTES) {
        setError(`Photo is ${formatBytes(file.size)}, above the 10 MB limit. Try a smaller export.`);
        return;
      }

      const objectUrl = URL.createObjectURL(file);
      setSelectedFile(file);
      setSourceUrl(objectUrl);
      setResult(null);
      void runPrediction(file, objectUrl);
    },
    [onClearRestored, runPrediction],
  );

  useEffect(() => {
    const onPaste = (event: ClipboardEvent) => {
      const items = event.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.type.startsWith('image/')) {
          const pasted = item.getAsFile();
          if (pasted) {
            acceptFile(pasted);
            break;
          }
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [acceptFile]);

  const handleClear = () => {
    onClearRestored();
    setSelectedFile(null);
    setSourceUrl(null);
    setResult(null);
    setError(null);
  };

  const activePhotoUrl = restoredEntry ? restoredEntry.thumbnailDataUrl || null : sourceUrl;
  // The to-scale family comparison is shown whenever the answer belongs to a family that
  // has one. The contenders are highlighted: the identified variant, or on a family-only
  // answer the classifier's guesses within that family.
  const guideFamily = activeResult?.final.family ?? null;
  const identifiedVariant =
    activeResult && activeResult.final.answer_kind === 'variant' ? activeResult.final.variant : null;
  const guideCandidates = !activeResult
    ? []
    : identifiedVariant
      ? [identifiedVariant]
      : activeResult.vit.top_k.filter((c) => c.family === guideFamily).map((c) => c.variant);

  // The cards show the finished result when there is one, else whatever has arrived so far.
  const shownProgress: StageProgress = activeResult
    ? { vit: activeResult.vit, ocr: activeResult.ocr, registry: activeResult.registry }
    : progress;

  const loadingText =
    health?.stages.ocr === 'ok'
      ? 'Identifying aircraft and reading tail registration…'
      : 'Identifying aircraft from the photo…';

  // Hidden pickers: one for files, one that opens the phone camera.
  const pickers = (
    <>
      <input
        ref={fileInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        onChange={(e) => {
          const picked = e.target.files?.[0];
          if (picked) acceptFile(picked);
          e.target.value = '';
        }}
      />
      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => {
          const picked = e.target.files?.[0];
          if (picked) acceptFile(picked);
          e.target.value = '';
        }}
      />
    </>
  );

  // No photo yet: the home page with the upload panel.
  if (!activePhotoUrl) {
    return (
      <>
        {pickers}
        <IdentifyLanding
          health={health}
          error={error}
          onBrowse={() => fileInputRef.current?.click()}
          onCamera={() => cameraInputRef.current?.click()}
          onDropFile={acceptFile}
          onNavigate={onNavigate}
        />
      </>
    );
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8 lg:py-10">
      {pickers}

      {
        /* Balanced photo-first layout (~60% photo + scale comparison, ~40% answer + matches) */
        <div className="space-y-8">
          <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12 lg:gap-10">
            {/* LEFT (~60%): the photograph and the to-scale comparison */}
            <div className="space-y-3.5 lg:col-span-7">
              {/* The whole photo is uploaded and shown; there is no crop frame. */}
              <img
                src={activePhotoUrl}
                alt={selectedFile?.name || restoredEntry?.filename || 'Uploaded aircraft'}
                className="max-h-[70vh] w-full rounded-2xl bg-navy-3 object-contain"
              />

              {/* Compact utility row */}
              <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
                <span className="truncate text-xs text-ink-muted">
                  {restoredEntry
                    ? `Saved scan · ${restoredEntry.filename}`
                    : selectedFile?.name}
                </span>

                <div className="flex flex-wrap items-center gap-4 text-sm">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => fileInputRef.current?.click()}
                    className="font-medium text-accent hover:underline disabled:opacity-50"
                  >
                    Choose another photo
                  </button>

                  <button
                    type="button"
                    disabled={loading}
                    onClick={handleClear}
                    className="text-ink-muted hover:text-ink disabled:opacity-50"
                  >
                    Clear
                  </button>
                </div>
              </div>

              {error && (
                <p role="alert" className="text-sm font-medium text-red-700">
                  {error}
                </p>
              )}

              {/* To-scale family comparison, whenever the answer's family has one */}
              {guideFamily && (
                <FamilyScaleGuide
                  family={guideFamily}
                  candidateVariants={guideCandidates}
                  identifiedVariant={identifiedVariant}
                  onOpenAircraftType={onOpenAircraftType}
                />
              )}
            </div>

            {/* RIGHT (~40%): Answer, Registration Prior & Single Visual Matches List */}
            <div className="lg:col-span-5">
              {loading ? (
                <div aria-live="polite" className="space-y-4 py-4">
                  <p className="text-base font-medium text-ink">Analyzing photo…</p>
                  <p className="text-sm text-ink-muted">{loadingText}</p>
                  <div className="space-y-3 pt-4">
                    <div className="h-9 w-3/4 animate-pulse rounded bg-subtle" />
                    <div className="h-4 w-full animate-pulse rounded bg-subtle" />
                    <div className="h-4 w-5/6 animate-pulse rounded bg-subtle" />
                  </div>
                </div>
              ) : activeResult ? (
                <AnswerPanel
                  key={activeResult.request_id}
                  result={activeResult}
                  catalogClasses={catalogClasses}
                  onOpenAircraftType={onOpenAircraftType}
                  onOpenCatalog={onOpenCatalog}
                  onOpenDetails={onOpenDetails}
                />
              ) : null}
            </div>
          </div>

          {/* The card this identification earned (only for the result on screen, not a saved one) */}
          {earnedCard && !restoredEntry && result && earnedCard.requestId === result.request_id && (
            <div
              role="status"
              className="flex flex-wrap items-center gap-x-7 gap-y-4 rounded-2xl bg-signal px-6 py-5 text-navy"
            >
              <img
                src={earnedCard.card.art}
                alt=""
                className="h-[72px] w-[128px] flex-none rounded-lg border-2 border-white bg-navy object-contain"
              />
              <div className="min-w-0 flex-[1_1_280px]">
                <p className="font-mono text-[13px] tracking-widest">
                  {earnedCard.isNew ? 'NEW CARD UNLOCKED' : 'ALREADY IN YOUR HANGAR'}
                </p>
                <p className="font-display text-[32px] font-bold uppercase leading-none">
                  {earnedCard.card.maker} {earnedCard.card.model}
                </p>
                <p className="mt-1">
                  {earnedCard.isNew
                    ? 'Flip the card for its history, specs and how to spot one.'
                    : 'You have collected this card before.'}
                </p>
              </div>
              <a
                href="/hangar"
                onClick={(event) => {
                  event.preventDefault();
                  onNavigate('hangar');
                }}
                className="inline-flex min-h-12 items-center rounded-[10px] bg-navy px-6 text-[17px] font-semibold text-white hover:bg-navy-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                View card
              </a>
            </div>
          )}

          {(loading || activeResult) && (
            <EvidenceCards
              health={health}
              progress={shownProgress}
              final={activeResult?.final ?? null}
              loading={loading}
            />
          )}
        </div>
      }
    </div>
  );
}
