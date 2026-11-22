import type { AppRoute } from '../layout/TopBar';

/** The pages that are planned but not built yet. When one is built, give it its own
 *  page component in App.tsx and remove its entry here. */
export type PlannedRoute = Extract<AppRoute, 'hangar' | 'play' | 'gallery' | 'ask'>;

const FEATURES: Record<PlannedRoute, { name: string; about: string }> = {
  hangar: {
    name: 'Hangar',
    about:
      'Every type you identify will become a trading card. Flip it for the story, the specs and how to spot one.',
  },
  play: {
    name: 'Beat the model',
    about: 'Same photo, same question. See whether you or AeroID names the plane correctly.',
  },
  gallery: {
    name: 'Gallery',
    about: 'Field photos taken by the team, each one labelled by type and registration.',
  },
  ask: {
    name: 'Ask AeroID',
    about: 'Ask how to tell an A350 from a 787, or why the model made the call it did.',
  },
};

interface ComingSoonPageProps {
  route: PlannedRoute;
  onGoIdentify: () => void;
}

/** One placeholder page stands in for every feature that is not built yet. */
export function ComingSoonPage({ route, onGoIdentify }: ComingSoonPageProps) {
  const feature = FEATURES[route];
  return (
    <section className="flex min-h-[calc(100vh-3.5rem)] items-center bg-navy px-4 py-16 text-white sm:px-6 lg:px-8">
      <div className="mx-auto flex w-full max-w-6xl flex-col items-start gap-5">
        <p className="font-mono text-[13px] tracking-widest text-signal">COMING SOON</p>
        <h1 className="font-display text-6xl font-bold uppercase leading-none sm:text-8xl">
          {feature.name}
        </h1>
        <p className="max-w-xl text-xl text-on-dark">{feature.about}</p>
        <button
          type="button"
          onClick={onGoIdentify}
          className="inline-flex min-h-12 items-center rounded-[10px] bg-signal px-6 text-[17px] font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
        >
          Identify an aircraft
        </button>
      </div>
    </section>
  );
}
