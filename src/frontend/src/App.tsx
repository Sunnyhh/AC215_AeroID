import { useCallback, useEffect, useState } from 'react';
import { fetchCatalog, fetchHealth, fetchPlayRounds } from './api/client';
import type { CatalogResponse, HealthResponse, HistoryItem, PredictResponse } from './api/types';
import { AskPage } from './components/ask/AskPage';
import { ContributePage } from './components/contribute/ContributePage';
import { GalleryPage } from './components/gallery/GalleryPage';
import { HangarPage } from './components/hangar/HangarPage';
import {
  AircraftTypeDrawer,
  type AircraftTypeTarget,
} from './components/drawers/AircraftTypeDrawer';
import { CatalogDrawer } from './components/drawers/CatalogDrawer';
import { DetailsDrawer } from './components/drawers/DetailsDrawer';
import { HistoryDrawer } from './components/drawers/HistoryDrawer';
import { IdentifyPage } from './components/identify/IdentifyPage';
import { TopBar, type AppRoute } from './components/layout/TopBar';
import { PlayPage } from './components/play/PlayPage';
import type { AircraftCard } from './data/cards';
import { PLAY_ROUNDS, ROUNDS_PER_GAME, type PlayRound } from './data/playRounds';
import { useHangar } from './hooks/useHangar';
import { useSessionHistory } from './hooks/useSessionHistory';

/** The address of each page. Identify is the home page. */
const ROUTE_PATHS: Record<AppRoute, string> = {
  identify: '/',
  hangar: '/hangar',
  play: '/play',
  gallery: '/gallery',
  ask: '/ask',
  contribute: '/contribute',
};

function routeFromPath(pathname: string): AppRoute {
  const match = (Object.keys(ROUTE_PATHS) as AppRoute[]).find(
    (route) => route !== 'identify' && pathname.startsWith(ROUTE_PATHS[route]),
  );
  return match ?? 'identify';
}

export function App() {
  const [route, setRoute] = useState<AppRoute>(() => routeFromPath(window.location.pathname));
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);

  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogOpen, setCatalogOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [typeTarget, setTypeTarget] = useState<AircraftTypeTarget | null>(null);

  const [restoredEntry, setRestoredEntry] = useState<HistoryItem | null>(null);
  const [activeResult, setActiveResult] = useState<PredictResponse | null>(null);
  const { items: historyItems, addEntry, clearHistory } = useSessionHistory();
  const hangar = useHangar();
  // Photos for the Play game: null until we know whether this machine has dataset photos.
  const [playPool, setPlayPool] = useState<PlayRound[] | null>(null);
  // The card earned by the latest identification, so the result page can announce it.
  const [earned, setEarned] = useState<{ requestId: string; card: AircraftCard; isNew: boolean } | null>(null);

  const navigate = useCallback((next: AppRoute) => {
    setRoute(next);
    const targetPath = ROUTE_PATHS[next];
    if (window.location.pathname !== targetPath) {
      window.history.pushState({}, '', targetPath);
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  useEffect(() => {
    const onPopState = () => setRoute(routeFromPath(window.location.pathname));
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const data = await fetchHealth();
        if (active) {
          setHealth(data);
          setHealthError(false);
        }
      } catch {
        if (active) setHealthError(true);
      }
    };
    poll();
    const timer = window.setInterval(poll, 30000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    let active = true;
    setCatalogLoading(true);
    fetchCatalog()
      .then((data) => {
        if (active) setCatalog(data);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setCatalogLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    fetchPlayRounds()
      .then((local) => setPlayPool(local.length >= ROUNDS_PER_GAME ? local : PLAY_ROUNDS))
      .catch(() => setPlayPool(PLAY_ROUNDS));
  }, []);

  const handleOpenCatalog = useCallback(() => {
    setCatalogOpen(true);
    if (!catalog && !catalogLoading) {
      setCatalogLoading(true);
      fetchCatalog()
        .then(setCatalog)
        .catch(() => {})
        .finally(() => setCatalogLoading(false));
    }
  }, [catalog, catalogLoading]);

  const { collect } = hangar;
  const handlePredictionComplete = useCallback(
    (entry: HistoryItem) => {
      addEntry(entry);
      const result = collect(entry.response);
      setEarned(result ? { requestId: entry.response.request_id, ...result } : null);
    },
    [addEntry, collect],
  );

  const handleSelectHistory = useCallback(
    (entry: HistoryItem) => {
      setRestoredEntry(entry);
      navigate('identify');
    },
    [navigate],
  );

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-ink">
      <TopBar
        route={route}
        onNavigate={navigate}
        health={health}
        healthError={healthError}
        historyCount={historyItems.length}
        onOpenCatalog={handleOpenCatalog}
        onOpenHistory={() => setHistoryOpen(true)}
        onOpenDetails={() => setDetailsOpen(true)}
      />

      <main className="flex-1">
        {route === 'contribute' ? (
          <ContributePage onGoIdentify={() => navigate('identify')} />
        ) : route === 'hangar' ? (
          <HangarPage
            collection={hangar.collection}
            onGoIdentify={() => navigate('identify')}
            onClear={hangar.clear}
          />
        ) : route === 'gallery' ? (
          <GalleryPage onGoContribute={() => navigate('contribute')} />
        ) : route === 'play' ? (
          playPool && <PlayPage pool={playPool} onGoIdentify={() => navigate('identify')} />
        ) : route === 'ask' ? (
          <AskPage health={health} latest={historyItems[0]?.response ?? null} />
        ) : (
          <IdentifyPage
            health={health}
            catalogClasses={catalog?.classes ?? []}
            restoredEntry={restoredEntry}
            onClearRestored={() => setRestoredEntry(null)}
            onResultChange={setActiveResult}
            onPredictionComplete={handlePredictionComplete}
            earnedCard={earned}
            onOpenAircraftType={setTypeTarget}
            onOpenCatalog={handleOpenCatalog}
            onOpenDetails={() => setDetailsOpen(true)}
            onNavigate={navigate}
          />
        )}
      </main>

      <CatalogDrawer
        open={catalogOpen}
        catalog={catalog}
        loading={catalogLoading}
        onClose={() => setCatalogOpen(false)}
        onSelectAircraft={(variant, family) => setTypeTarget({ variant, family })}
        onGoContribute={() => navigate('contribute')}
      />

      <AircraftTypeDrawer
        target={typeTarget}
        classes={catalog?.classes ?? []}
        onClose={() => setTypeTarget(null)}
        onSelectVariant={(variant) => setTypeTarget({ variant })}
        onGoContribute={() => navigate('contribute')}
      />

      <HistoryDrawer
        open={historyOpen}
        items={historyItems}
        onClose={() => setHistoryOpen(false)}
        onSelect={handleSelectHistory}
        onClear={() => {
          clearHistory();
          setRestoredEntry(null);
        }}
      />

      <DetailsDrawer
        open={detailsOpen}
        health={health}
        result={activeResult}
        onClose={() => setDetailsOpen(false)}
      />
    </div>
  );
}

export default App;
