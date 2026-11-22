import type { HealthResponse } from '../../api/types';

export type AppRoute = 'identify' | 'contribute';

interface TopBarProps {
  route: AppRoute;
  onNavigate: (route: AppRoute) => void;
  health: HealthResponse | null;
  healthError: boolean;
  historyCount: number;
  onOpenCatalog: () => void;
  onOpenHistory: () => void;
  onOpenDetails: () => void;
}

export function TopBar({
  route,
  onNavigate,
  health,
  healthError,
  historyCount,
  onOpenCatalog,
  onOpenHistory,
  onOpenDetails,
}: TopBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-rule bg-surface">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-6">
          <button
            type="button"
            onClick={() => onNavigate('identify')}
            className="inline-flex items-center gap-2 text-lg font-semibold tracking-tight text-ink hover:text-accent focus:outline-none"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 20 20"
              fill="none"
              aria-hidden="true"
              className="text-accent"
            >
              <path
                d="M2.5 14.5L11.5 3.5H16.5L13.5 14.5H2.5Z"
                fill="currentColor"
                fillOpacity="0.16"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinejoin="round"
              />
              <path d="M2.5 16.5H17.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
            AeroID
          </button>

          <nav aria-label="Primary" className="flex items-center gap-5 text-sm">
            <button
              type="button"
              onClick={() => onNavigate('identify')}
              aria-current={route === 'identify' ? 'page' : undefined}
              className={`py-1 font-medium transition-colors ${
                route === 'identify'
                  ? 'text-ink underline decoration-accent decoration-2 underline-offset-8'
                  : 'text-ink-muted hover:text-ink'
              }`}
            >
              Identify
            </button>
            <button
              type="button"
              onClick={() => onNavigate('contribute')}
              aria-current={route === 'contribute' ? 'page' : undefined}
              className={`py-1 font-medium transition-colors ${
                route === 'contribute'
                  ? 'text-ink underline decoration-accent decoration-2 underline-offset-8'
                  : 'text-ink-muted hover:text-ink'
              }`}
            >
              Contribute
            </button>
          </nav>
        </div>

        <div className="flex items-center gap-4 text-sm">
          <button
            type="button"
            onClick={onOpenCatalog}
            className="font-medium text-ink-secondary transition-colors hover:text-ink"
          >
            <span className="hidden sm:inline">Supported aircraft</span>
            <span className="sm:hidden">Catalog</span>
          </button>

          <button
            type="button"
            onClick={onOpenHistory}
            className="font-medium text-ink-secondary transition-colors hover:text-ink"
          >
            History{historyCount > 0 ? ` (${historyCount})` : ''}
          </button>

          <button
            type="button"
            onClick={onOpenDetails}
            className="rounded-md border border-rule px-2.5 py-1 text-sm font-medium text-ink-secondary transition-colors hover:border-rule-strong hover:text-ink"
          >
            Details
          </button>
        </div>
      </div>

      {/* Visible on all screen sizes including phones */}
      {healthError && (
        <div
          role="alert"
          className="border-t border-red-200 bg-red-50 px-4 py-2 text-center text-sm text-red-800"
        >
          Cannot reach the AeroID backend API. Check that the server is running.
        </div>
      )}

      {!healthError && health?.is_stub && (
        <div className="border-t border-amber-200 bg-amber-50 px-4 py-2 text-center text-sm text-amber-900">
          Running with sample responses because no model weights are loaded locally.
        </div>
      )}
    </header>
  );
}
