import type { ReactNode } from 'react';
import type {
  FinalResult,
  HealthResponse,
  OcrResult,
  RegistryResult,
  VitResult,
} from '../../api/types';

/** What has arrived so far while a photo is being identified. A stage that has not
 *  finished yet is simply missing, and its card shows "working". */
export interface StageProgress {
  vit?: VitResult | null;
  ocr?: OcrResult | null;
  registry?: RegistryResult | null;
}

interface EvidenceCardsProps {
  health: HealthResponse | null;
  progress: StageProgress;
  final: FinalResult | null;
  /** True while the request is still running. */
  loading: boolean;
}

function Working({ label, dark = false }: { label: string; dark?: boolean }) {
  return (
    <p className={`flex items-center gap-2 text-[15px] ${dark ? 'text-on-dark' : 'text-ink-muted'}`}>
      <span aria-hidden="true" className="h-2.5 w-2.5 animate-pulse rounded-full bg-signal" />
      {label}
    </p>
  );
}

function Card({
  number,
  title,
  done,
  dark = false,
  children,
}: {
  number: string;
  title: string;
  done: boolean;
  dark?: boolean;
  children: ReactNode;
}) {
  return (
    <div
      className={`flex min-h-[150px] flex-col gap-3 rounded-[14px] p-5 ${
        dark ? 'bg-navy text-white' : 'border border-rule bg-surface'
      }`}
    >
      <p
        className={`flex items-center justify-between font-mono text-[12px] tracking-widest ${
          dark ? 'text-signal' : 'text-ink-muted'
        }`}
      >
        <span>
          {number} {title}
        </span>
        {done && (
          <svg
            role="img"
            aria-label="done"
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M4 12l5 5L20 6" />
          </svg>
        )}
      </p>
      {children}
    </div>
  );
}

/**
 * The four steps of an identification, side by side: the classifier, the registration
 * reading, the registry lookup and the verdict. While the request is running, each card
 * fills in as soon as the backend reports that step, so the wait shows real progress.
 */
export function EvidenceCards({ health, progress, final, loading }: EvidenceCardsProps) {
  const { vit, ocr, registry } = progress;
  const ocrOn = !health || health.stages.ocr === 'ok' || health.stages.ocr === 'stub';
  const registryOn = !health || health.stages.registry === 'ok' || health.stages.registry === 'stub';
  const llmName = final?.model_name ?? health?.llm_model ?? null;

  const hasRecord = Boolean(
    registry && (registry.status === 'ok' || registry.status === 'stub') && registry.aircraft_type,
  );
  const agreement =
    registry?.agreement === 'variant'
      ? { text: 'Matches the photo', tone: 'bg-emerald-100 text-emerald-800' }
      : registry?.agreement === 'family'
        ? { text: 'Same family as the photo', tone: 'bg-emerald-100 text-emerald-800' }
        : registry?.agreement === 'not_in_model'
          ? { text: 'A type the classifier does not know', tone: 'bg-amber-100 text-amber-900' }
          : registry?.agreement === 'none'
            ? { text: 'Differs from the photo', tone: 'bg-red-100 text-red-800' }
            : null;

  const decidedBy = !final
    ? null
    : final.decided_by === 'llm'
      ? 'The LLM chose this from the photo and the evidence.'
      : final.decided_by === 'registry'
        ? final.model_name
          ? 'The registry record decided it; the LLM checked it against the photo.'
          : 'The registry record decided it.'
        : final.model_name
          ? 'The LLM was not sure, so the classifier decided.'
          : 'The classifier decided it.';

  return (
    <section aria-label="The evidence" className="space-y-4">
      <h2 className="font-display text-[32px] font-bold uppercase leading-none">The evidence</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card number="01" title="VISION MODEL" done={Boolean(vit)}>
          {vit ? (
            <>
              <div>
                <div className="flex items-baseline justify-between gap-3 font-semibold">
                  <span>{vit.label}</span>
                  <span className="tabular-nums">{Math.round(vit.confidence * 100)}%</span>
                </div>
                <div className="mt-1.5 h-2.5 rounded-full bg-subtle">
                  <div
                    className="h-2.5 rounded-full bg-navy"
                    style={{ width: `${Math.max(Math.round(vit.confidence * 100), 2)}%` }}
                  />
                </div>
              </div>
              <p className="text-sm text-ink-muted">Its best guess from the shape of the aircraft alone.</p>
            </>
          ) : loading ? (
            <Working label="Looking at the airframe…" />
          ) : (
            <p className="text-[15px] text-ink-muted">No result.</p>
          )}
        </Card>

        <Card number="02" title="REGISTRATION" done={Boolean(ocr)}>
          {ocr ? (
            ocr.registration ? (
              <>
                <span className="self-start rounded-md bg-navy px-3 py-1 font-mono text-2xl tracking-wider text-signal">
                  {ocr.registration}
                </span>
                <p className="text-sm text-ink-muted">{ocr.detail ?? 'Read from the photo.'}</p>
              </>
            ) : (
              <>
                <p className="text-xl font-semibold">None readable</p>
                <p className="text-sm text-ink-muted">
                  {ocr.status === 'not_configured'
                    ? 'Registration reading is not switched on.'
                    : ocr.status === 'error'
                      ? 'The registration reader failed on this photo.'
                      : 'No registration could be read from this photo.'}
                </p>
              </>
            )
          ) : loading && ocrOn ? (
            <Working label="Reading the registration…" />
          ) : (
            <p className="text-[15px] text-ink-muted">Registration reading is not switched on.</p>
          )}
        </Card>

        <Card number="03" title="REGISTRY" done={Boolean(registry)}>
          {registry ? (
            hasRecord ? (
              <>
                <p className="text-xl font-semibold">{registry.aircraft_type}</p>
                {agreement && (
                  <span className={`self-start rounded-full px-3 py-1 text-sm font-semibold ${agreement.tone}`}>
                    {agreement.text}
                  </span>
                )}
                {registry.detail && <p className="text-sm text-ink-muted">{registry.detail}</p>}
              </>
            ) : (
              <>
                <p className="text-xl font-semibold">
                  {registry.status === 'no_match' ? 'Not in the registry' : 'Not looked up'}
                </p>
                <p className="text-sm text-ink-muted">
                  {registry.status === 'no_match'
                    ? 'The registry does not know this registration.'
                    : registry.status === 'not_configured'
                      ? 'The registry lookup is not switched on.'
                      : 'There was no registration to look up.'}
                </p>
              </>
            )
          ) : loading && registryOn ? (
            <Working label={ocr ? 'Checking the records…' : 'Waiting for a registration…'} />
          ) : (
            <p className="text-[15px] text-ink-muted">The registry lookup is not switched on.</p>
          )}
        </Card>

        <Card number="04" title="VERDICT" done={Boolean(final)} dark>
          {final ? (
            <>
              <p className="text-xl font-semibold">{final.aircraft_type}</p>
              <p className="text-sm text-on-dark">{decidedBy}</p>
              {final.model_name && (
                <p className="mt-auto font-mono text-[12px] text-on-dark-muted">{final.model_name}</p>
              )}
            </>
          ) : loading ? (
            <Working dark label={llmName ? 'Weighing the evidence…' : 'Deciding…'} />
          ) : (
            <p className="text-[15px] text-on-dark">No verdict.</p>
          )}
        </Card>
      </div>
    </section>
  );
}
