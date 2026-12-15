import type { HealthResponse } from '../../api/types';

/** Every page the top bar can switch to. App.tsx maps each one to an address. */
export type AppRoute = 'identify' | 'hangar' | 'play' | 'gallery' | 'ask' | 'contribute';

/** The feature pages, in the order they appear on the left of the bar. */
const NAV: { route: AppRoute; label: string }[] = [
  { route: 'identify', label: 'Identify' },
  { route: 'hangar', label: 'Hangar' },
  { route: 'play', label: 'Play' },
  { route: 'gallery', label: 'Gallery' },
  { route: 'ask', label: 'Ask' },
];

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

const FOCUS = 'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal';

/** One link in the bar; the current page is yellow with a yellow underline. */
function navClass(active: boolean): string {
  return `inline-flex min-h-14 items-center border-b-[3px] text-[15px] font-semibold transition-colors ${FOCUS} ${
    active ? 'border-signal text-signal' : 'border-transparent text-on-dark hover:text-white'
  }`;
}

const TOOL_CLASS = `inline-flex min-h-11 items-center text-sm font-medium text-on-dark-muted transition-colors hover:text-white ${FOCUS}`;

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
    <header className="sticky top-0 z-30 border-b border-navy-line bg-navy">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 px-4 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center gap-x-6">
          <button
            type="button"
            onClick={() => onNavigate('identify')}
            aria-label="AeroID home"
            className={`inline-flex min-h-14 items-center font-display text-[26px] font-bold tracking-wider text-white ${FOCUS}`}
          >
            AERO<span className="text-signal">ID</span>
          </button>

          <nav aria-label="Primary" className="flex flex-wrap items-center gap-x-5">
            {NAV.map((item) => (
              <button
                key={item.route}
                type="button"
                onClick={() => onNavigate(item.route)}
                aria-current={route === item.route ? 'page' : undefined}
                className={navClass(route === item.route)}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </div>

        <div className="flex flex-wrap items-center gap-x-5">
          <button type="button" onClick={onOpenCatalog} className={TOOL_CLASS}>
            <span className="hidden sm:inline">Supported aircraft</span>
            <span className="sm:hidden">Catalog</span>
          </button>

          <button type="button" onClick={onOpenHistory} className={TOOL_CLASS}>
            History{historyCount > 0 ? ` (${historyCount})` : ''}
          </button>

          <button type="button" onClick={onOpenDetails} className={TOOL_CLASS}>
            Details
          </button>

          <button
            type="button"
            onClick={() => onNavigate('contribute')}
            aria-current={route === 'contribute' ? 'page' : undefined}
            className={navClass(route === 'contribute')}
          >
            Contribute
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
