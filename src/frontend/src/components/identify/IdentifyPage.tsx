import { useCallback, useEffect, useRef, useState } from 'react';
import { Upload } from 'lucide-react';
import { ApiError, fetchSamples, predictAircraft } from '../../api/client';
import type {
  ContributeClass,
  CropBox,
  HealthResponse,
  HistoryItem,
  PredictResponse,
  SamplePhoto,
} from '../../api/types';
import { createThumbnailDataUrl, formatBytes } from '../../lib/imageTools';
import type { AircraftTypeTarget } from '../drawers/AircraftTypeDrawer';
import { AnswerPanel } from './AnswerPanel';
import { FamilyScaleGuide } from './FamilyScaleGuide';
import { PhotoFrame } from './PhotoFrame';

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
}

function frameCaption(
  modelViewBox: CropBox | null,
  hasUserCrop: boolean,
  showFocusMap: boolean,
): string {
  if (showFocusMap) {
    return 'Shows general image focus inside the white square, not why a specific variant was picked.';
  }
  if (hasUserCrop) {
    return 'Checking inside the white square. Drag to adjust, or reset to the full photo.';
  }
  if (modelViewBox && (modelViewBox.width < 0.96 || modelViewBox.height < 0.96)) {
    return 'The model only looked inside the white square. Drag the square to reframe.';
  }
  return 'Drag the corners to focus on the aircraft.';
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
}: IdentifyPageProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [samples, setSamples] = useState<SamplePhoto[]>([]);
  const [dragActive, setDragActive] = useState(false);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [sourceUrl, setSourceUrl] = useState<string | null>(null);
  const [sampleMeta, setSampleMeta] = useState<SamplePhoto | null>(null);
  const [cropBox, setCropBox] = useState<CropBox | null>(null);
  const [userRegistration, setUserRegistration] = useState('');
  const [showFocusMap, setShowFocusMap] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PredictResponse | null>(null);

  useEffect(() => {
    fetchSamples().then(setSamples).catch(() => setSamples([]));
  }, []);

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
    async (
      file: File,
      previewUrl: string,
      nextCrop: CropBox | null,
      nextRegistration: string,
    ) => {
      setLoading(true);
      setError(null);
      try {
        const prediction = await predictAircraft(file, file.name, {
          topK: 5,
          cropBox: nextCrop,
          registration: nextRegistration || null,
        });
        setResult(prediction);

        const thumbUrl = await createThumbnailDataUrl(previewUrl);
        onPredictionComplete({
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          timestamp: new Date().toISOString(),
          filename: prediction.filename,
          cropBox: nextCrop,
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
    (file: File, meta: SamplePhoto | null = null) => {
      onClearRestored();
      setError(null);
      setCropBox(null);
      setUserRegistration('');
      setShowFocusMap(false);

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
      setSampleMeta(meta);
      setResult(null);
      void runPrediction(file, objectUrl, null, '');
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
            acceptFile(pasted, null);
            break;
          }
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [acceptFile]);

  const handleSampleClick = async (sample: SamplePhoto) => {
    setError(null);
    try {
      const response = await fetch(sample.file);
      if (!response.ok) throw new Error('Failed to fetch sample');
      const blob = await response.blob();
      const file = new File([blob], sample.filename, { type: blob.type || 'image/jpeg' });
      acceptFile(file, sample);
    } catch {
      setError(`Could not load sample "${sample.title}".`);
    }
  };

  const handleFrameCommit = (box: CropBox) => {
    setCropBox(box);
    if (selectedFile && sourceUrl) {
      void runPrediction(selectedFile, sourceUrl, box, userRegistration);
    }
  };

  const handleResetFrame = () => {
    setCropBox(null);
    if (selectedFile && sourceUrl) {
      void runPrediction(selectedFile, sourceUrl, null, userRegistration);
    }
  };

  const handleRegistrationSubmit = (reg: string) => {
    setUserRegistration(reg);
    if (selectedFile && sourceUrl) {
      void runPrediction(selectedFile, sourceUrl, cropBox, reg);
    }
  };

  const handleClear = () => {
    onClearRestored();
    setSelectedFile(null);
    setSourceUrl(null);
    setSampleMeta(null);
    setCropBox(null);
    setUserRegistration('');
    setShowFocusMap(false);
    setResult(null);
    setError(null);
  };

  const activePhotoUrl = restoredEntry ? restoredEntry.thumbnailDataUrl || null : sourceUrl;
  const activeCropBox = restoredEntry ? restoredEntry.cropBox : cropBox;
  const ocrBbox = activeResult?.ocr.status === 'ok' ? activeResult.ocr.bbox : null;
  const modelViewBox = activeResult?.vit.model_view_box ?? null;
  const attentionMap = activeResult?.vit.attention_map ?? null;
  const isInteractive = !restoredEntry && Boolean(selectedFile) && !loading;

  // Keep hero photo clean (undimmed) on confident variant answers; dim softly only when unsure/family/conflict.
  const dimOutside = Boolean(
    activeResult && activeResult.final.answer_kind !== 'variant',
  );

  // Show to-scale fuselage comparison under the photo on multi-variant family answers (balances columns).
  const guideFamily =
    activeResult && activeResult.final.answer_kind === 'family'
      ? activeResult.final.family
      : null;
  const guideCandidates = activeResult
    ? activeResult.vit.top_k
        .filter((c) => c.family === guideFamily)
        .map((c) => c.variant)
    : [];

  const loadingText = userRegistration
    ? 'Identifying aircraft and checking registration…'
    : health?.stages.ocr === 'ok'
      ? 'Identifying aircraft and reading tail registration…'
      : 'Identifying aircraft from the photo…';

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8 lg:py-10">
      <input
        ref={fileInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        onChange={(e) => {
          const picked = e.target.files?.[0];
          if (picked) acceptFile(picked, null);
          e.target.value = '';
        }}
      />

      {!activePhotoUrl ? (
        /* Clean, jargon-free landing state with 3-outcome sample tour */
        <div className="mx-auto max-w-3xl space-y-10 py-4">
          <div className="space-y-2">
            <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
              Identify an aircraft from a photo
            </h1>
            <p className="text-base text-ink-secondary">
              Drop a photograph or try one of the samples below. Identifies 100 commercial and
              general-aviation aircraft types.
            </p>
          </div>

          <div
            role="button"
            tabIndex={0}
            onClick={() => fileInputRef.current?.click()}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const dropped = e.dataTransfer.files?.[0];
              if (dropped) acceptFile(dropped, null);
            }}
            className={`flex min-h-[250px] flex-col items-center justify-center rounded-xl border-2 border-dashed bg-surface px-6 py-12 text-center transition-colors ${
              dragActive
                ? 'border-accent bg-accent-soft'
                : 'border-rule-strong hover:border-accent/60'
            }`}
          >
            <Upload className="h-6 w-6 text-accent" strokeWidth={1.75} />
            <p className="mt-4 text-base font-medium text-ink">
              Drop an aircraft photo here, or click to choose
            </p>
            <p className="mt-1.5 text-sm text-ink-muted">
              JPEG, PNG, or WebP up to 10 MB · paste from clipboard also works
            </p>
          </div>

          {error && (
            <p role="alert" className="text-sm font-medium text-red-700">
              {error}
            </p>
          )}

          {samples.length > 0 && (
            <section aria-label="Sample aircraft photos" className="space-y-3">
              <h2 className="text-sm font-medium text-ink-muted">
                Or tour the three outcomes with a sample photo
              </h2>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                {samples.map((sample) => (
                  <button
                    key={sample.id}
                    type="button"
                    onClick={() => handleSampleClick(sample)}
                    className="group overflow-hidden rounded-lg border border-rule bg-surface text-left transition-colors hover:border-accent/50"
                  >
                    <div className="aspect-4/3 overflow-hidden bg-subtle">
                      <img
                        src={sample.file}
                        alt={`${sample.title} — ${sample.subtitle}`}
                        loading="lazy"
                        className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]"
                      />
                    </div>
                    <div className="px-3.5 py-2.5">
                      <p className="text-sm font-semibold text-ink">{sample.title}</p>
                      <p className="text-xs text-ink-muted">{sample.subtitle}</p>
                    </div>
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>
      ) : (
        /* Balanced photo-first layout (~60% photo + scale comparison, ~40% answer + matches) */
        <div className="space-y-8">
          <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12 lg:gap-10">
            {/* LEFT (~60%): Hero Photograph, Square Frame & To-Scale Comparison */}
            <div className="space-y-3.5 lg:col-span-7">
              <PhotoFrame
                imageUrl={activePhotoUrl}
                alt={selectedFile?.name || restoredEntry?.filename || 'Uploaded aircraft'}
                modelViewBox={modelViewBox}
                attentionMap={attentionMap}
                showFocusMap={showFocusMap}
                dimOutside={dimOutside}
                ocrBbox={ocrBbox}
                ocrRegistration={activeResult?.ocr.registration ?? null}
                interactive={isInteractive}
                onFrameCommit={handleFrameCommit}
              />

              {/* Honest, plain-language framing note */}
              {activeResult && (
                <p className="text-sm leading-snug text-ink-secondary">
                  {frameCaption(modelViewBox, Boolean(activeCropBox), showFocusMap)}
                </p>
              )}

              {/* Compact utility row */}
              <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
                <span className="truncate text-xs text-ink-muted">
                  {restoredEntry
                    ? `Saved scan · ${restoredEntry.filename}`
                    : sampleMeta
                      ? `${sampleMeta.subtitle} · ${sampleMeta.license}`
                      : selectedFile?.name}
                </span>

                <div className="flex flex-wrap items-center gap-4 text-sm">
                  {activeCropBox && !restoredEntry && (
                    <button
                      type="button"
                      disabled={loading}
                      onClick={handleResetFrame}
                      className="font-medium text-ink-secondary hover:text-ink disabled:opacity-50"
                    >
                      Reset frame
                    </button>
                  )}

                  {attentionMap && (
                    <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-ink-muted hover:text-ink">
                      <input
                        type="checkbox"
                        checked={showFocusMap}
                        onChange={(e) => setShowFocusMap(e.target.checked)}
                        className="rounded border-rule-strong accent-accent"
                      />
                      Focus map
                    </label>
                  )}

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

              {/* To-scale family comparison under the photo balances the two-column layout */}
              {guideFamily && (
                <FamilyScaleGuide
                  family={guideFamily}
                  candidateVariants={guideCandidates}
                  onOpenAircraftType={onOpenAircraftType}
                />
              )}

              {/* Compact 3-outcome sample switcher below the photo */}
              {samples.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 border-t border-rule pt-4 text-sm">
                  <span className="mr-1 text-xs text-ink-muted">Samples:</span>
                  {samples.map((sample) => (
                    <button
                      key={sample.id}
                      type="button"
                      disabled={loading}
                      onClick={() => handleSampleClick(sample)}
                      className={`rounded-md border px-2.5 py-1 text-sm transition-colors ${
                        sampleMeta?.id === sample.id && !restoredEntry
                          ? 'border-accent bg-accent text-white'
                          : 'border-rule bg-surface text-ink-secondary hover:border-rule-strong hover:text-ink'
                      }`}
                    >
                      {sample.title}
                    </button>
                  ))}
                </div>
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
                  userRegistration={userRegistration}
                  canLookupRegistration={!restoredEntry && Boolean(selectedFile)}
                  loading={loading}
                  onRegistrationSubmit={handleRegistrationSubmit}
                  onOpenAircraftType={onOpenAircraftType}
                  onOpenCatalog={onOpenCatalog}
                  onOpenDetails={onOpenDetails}
                />
              ) : null}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
