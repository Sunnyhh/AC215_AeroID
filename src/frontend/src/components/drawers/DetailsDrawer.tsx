import { X } from 'lucide-react';
import type { HealthResponse, PredictResponse, StageStatus } from '../../api/types';
import { useDrawerA11y } from '../../hooks/useDrawerA11y';

interface DetailsDrawerProps {
  open: boolean;
  health: HealthResponse | null;
  result: PredictResponse | null;
  onClose: () => void;
}

function formatStatus(status: StageStatus, isDemoRegistry = false): string {
  switch (status) {
    case 'ok':
      return 'Active';
    case 'no_match':
      return isDemoRegistry ? 'Not in demo data' : 'No match';
    case 'skipped':
      return 'Skipped';
    case 'not_configured':
      return 'Not configured';
    case 'stub':
      return isDemoRegistry ? 'Demo (7 sample records)' : 'Stub';
    case 'error':
      return 'Error';
  }
}

export function DetailsDrawer({ open, health, result, onClose }: DetailsDrawerProps) {
  const panelRef = useDrawerA11y(open, onClose);
  if (!open) return null;

  const stages = result
    ? [
        { name: 'Vision (ViT)', status: result.vit.status, ms: result.vit.latency_ms },
        { name: 'Tail OCR', status: result.ocr.status, ms: result.ocr.latency_ms },
        { name: 'Registry lookup', status: result.registry.status, ms: result.registry.latency_ms },
        { name: 'Router', status: result.router.status, ms: result.router.latency_ms },
        { name: 'Synthesis', status: result.final.status, ms: result.final.latency_ms },
      ]
    : health
      ? [
          { name: 'Vision (ViT)', status: health.stages.vit, ms: null },
          { name: 'Tail OCR', status: health.stages.ocr, ms: null },
          { name: 'Registry lookup', status: health.stages.registry, ms: null },
          { name: 'Router', status: health.stages.router, ms: null },
          { name: 'Synthesis', status: health.stages.synthesis, ms: null },
        ]
      : [];

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
      <div className="fixed inset-0" aria-hidden="true" onClick={onClose} />

      <aside
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label="Technical details"
        className="relative z-10 flex h-full w-full max-w-lg flex-col border-l border-rule bg-surface shadow-xl focus:outline-none"
      >
        <div className="flex items-center justify-between border-b border-rule px-6 py-4">
          <h2 className="text-lg font-semibold text-ink">Technical details</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close details"
            className="rounded-md p-1 text-ink-muted hover:bg-subtle hover:text-ink"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5 text-sm">
          {/* Model & Runtime Summary */}
          <section className="space-y-2">
            <h3 className="font-semibold text-ink">Backend runtime</h3>
            <dl className="divide-y divide-rule border-y border-rule">
              <div className="flex justify-between py-2">
                <dt className="text-ink-muted">Model</dt>
                <dd className="font-mono text-[13px] text-ink">{health?.model ?? 'Unavailable'}</dd>
              </div>
              <div className="flex justify-between py-2">
                <dt className="text-ink-muted">Input resolution</dt>
                <dd className="tabular-nums text-ink">
                  {health?.img_size ? `${health.img_size} × ${health.img_size} px` : '—'}
                </dd>
              </div>
              <div className="flex justify-between py-2">
                <dt className="text-ink-muted">Supported classes</dt>
                <dd className="tabular-nums text-ink">{health?.num_classes ?? '—'}</dd>
              </div>
              {result && (
                <>
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-muted">Request ID</dt>
                    <dd className="font-mono text-[13px] text-ink">{result.request_id}</dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-muted">Total latency</dt>
                    <dd className="tabular-nums text-ink">{result.pipeline.total_latency_ms} ms</dd>
                  </div>
                  {result.user_registration && (
                    <div className="flex justify-between py-2">
                      <dt className="text-ink-muted">User registration</dt>
                      <dd className="font-mono text-[13px] text-ink">{result.user_registration}</dd>
                    </div>
                  )}
                  <div className="flex justify-between py-2">
                    <dt className="text-ink-muted">Decision method</dt>
                    <dd className="font-mono text-[13px] text-ink">
                      {result.final.method} ({result.final.decided_by})
                    </dd>
                  </div>
                  {result.vit.model_view_box && (
                    <div className="flex justify-between py-2">
                      <dt className="text-ink-muted">Kept model frame</dt>
                      <dd className="font-mono text-[13px] tabular-nums text-ink">
                        {Math.round(result.vit.model_view_box.width * 100)}% W ×{' '}
                        {Math.round(result.vit.model_view_box.height * 100)}% H
                        {result.crop_applied ? ' (user crop)' : ' (center-crop)'}
                      </dd>
                    </div>
                  )}
                  {result.vit.attention_map && (
                    <div className="flex justify-between py-2">
                      <dt className="text-ink-muted">Saliency map</dt>
                      <dd className="font-mono text-[13px] text-ink">
                        12-layer CLS rollout ({result.vit.attention_map.grid_size}×
                        {result.vit.attention_map.grid_size})
                      </dd>
                    </div>
                  )}
                </>
              )}
            </dl>
          </section>

          {/* Pipeline Stages */}
          {stages.length > 0 && (
            <section className="space-y-2">
              <h3 className="font-semibold text-ink">Pipeline stages</h3>
              <dl className="divide-y divide-rule border-y border-rule">
                {stages.map((stage) => (
                  <div key={stage.name} className="flex items-center justify-between py-2">
                    <dt className="text-ink-secondary">{stage.name}</dt>
                    <dd className="flex items-center gap-3">
                      {stage.ms !== null && (
                        <span className="tabular-nums text-ink-muted">{stage.ms} ms</span>
                      )}
                      <span className="font-mono text-[13px] text-ink">
                        {formatStatus(
                          stage.status,
                          stage.name === 'Registry lookup' &&
                            (Boolean(result?.registry.is_demo) || health?.stages.registry === 'stub'),
                        )}
                      </span>
                    </dd>
                  </div>
                ))}
              </dl>
            </section>
          )}

          {/* Raw Softmax Breakdown */}
          {result && (
            <section className="space-y-2">
              <div className="flex items-baseline justify-between">
                <h3 className="font-semibold text-ink">Raw ViT softmax</h3>
                <span className="text-ink-muted">
                  Family ({result.vit.family}): {(result.vit.family_confidence * 100).toFixed(1)}%
                </span>
              </div>
              <ul className="divide-y divide-rule border-y border-rule">
                {result.vit.top_k.map((c, idx) => (
                  <li key={`${c.variant}-${idx}`} className="flex justify-between py-1.5">
                    <span className="text-ink-secondary">{c.label}</span>
                    <span className="font-mono text-[13px] tabular-nums text-ink">
                      {(c.confidence * 100).toFixed(2)}%
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* Raw JSON Response */}
          {result && (
            <section className="space-y-2">
              <h3 className="font-semibold text-ink">Response JSON</h3>
              <pre className="max-h-72 overflow-auto rounded-lg border border-rule bg-subtle p-3 font-mono text-[12px] leading-relaxed text-ink">
                {JSON.stringify(result, null, 2)}
              </pre>
            </section>
          )}

          <div className="border-t border-rule pt-4 text-sm text-ink-muted">
            Interactive OpenAPI schema:{' '}
            <a
              href="/api/docs"
              target="_blank"
              rel="noreferrer"
              className="font-medium text-accent hover:underline"
            >
              /api/docs
            </a>
          </div>
        </div>
      </aside>
    </div>
  );
}
