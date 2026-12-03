import { useState, type MouseEvent } from 'react';
import type { HealthResponse } from '../../api/types';
import { AirportSkyline } from '../layout/AirportSkyline';
import type { AppRoute } from '../layout/TopBar';

interface IdentifyLandingProps {
  health: HealthResponse | null;
  error: string | null;
  /** Open the file picker. */
  onBrowse: () => void;
  /** Open the phone camera (falls back to the file picker on a laptop). */
  onCamera: () => void;
  /** A photo was dropped on the upload panel. */
  onDropFile: (file: File) => void;
  onNavigate: (route: AppRoute) => void;
}

const PLANE_PATH =
  'M12 2c.8 0 1.4 1 1.4 2.4V9l7.6 4.6v1.8L13.4 13v5l2.2 1.6V21L12 20l-3.6 1v-1.4L10.6 18v-5L3 15.4v-1.8L10.6 9V4.4C10.6 3 11.2 2 12 2z';

const TILES: { route: AppRoute; path: string; name: string; about: string }[] = [
  {
    route: 'hangar',
    path: '/hangar',
    name: 'Hangar',
    about: 'Every type you identify becomes a trading card. Flip it for the story and specs.',
  },
  {
    route: 'play',
    path: '/play',
    name: 'Beat the model',
    about: 'Same photo, same question. See whether you or AeroID names the plane correctly.',
  },
  {
    route: 'gallery',
    path: '/gallery',
    name: 'Gallery',
    about: 'Field photos taken by the team, each one labelled by type and registration.',
  },
  {
    route: 'ask',
    path: '/ask',
    name: 'Ask AeroID',
    about: 'Ask how to tell an A350 from a 787, or why the model made the call it did.',
  },
];

/** Small "SOON" tag for a feature or pipeline stage that is not live yet. */
function Soon({ dark = false }: { dark?: boolean }) {
  return (
    <span
      className={`ml-2 rounded-full border px-2 py-px font-mono text-xs font-normal ${
        dark ? 'border-[#5e7a96] text-on-dark' : 'border-[#7a8a9b] text-ink-muted'
      }`}
    >
      SOON
    </span>
  );
}

/** The home page before a photo is chosen: hero with the upload panel, model facts,
 *  how the pipeline decides, and links to the other features. */
export function IdentifyLanding({
  health,
  error,
  onBrowse,
  onCamera,
  onDropFile,
  onNavigate,
}: IdentifyLandingProps) {
  const [dragActive, setDragActive] = useState(false);

  // A pipeline stage shows "SOON" until the backend reports it as live.
  const ocrLive = health?.stages.ocr === 'ok';
  const registryLive = health?.stages.registry === 'ok';
  const verdictLive = Boolean(health?.llm_model);

  const go = (route: AppRoute) => (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault();
    onNavigate(route);
  };

  return (
    <div>
      <header className="relative isolate overflow-hidden bg-navy px-4 pb-60 pt-14 text-white sm:px-6 lg:px-8">
        <AirportSkyline className="absolute bottom-0 right-0 -z-10 h-60 w-auto max-w-none overflow-visible" />
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-12 gap-y-8">
          <div className="flex min-w-0 flex-[1_1_420px] flex-col gap-5">
            <p className="font-mono text-[13px] tracking-widest text-signal">
              AIRCRAFT IDENTIFICATION FROM A PHOTO
            </p>
            <h1 className="font-display text-[clamp(46px,7vw,76px)] font-bold uppercase leading-[0.98]">
              Know exactly what just flew over.
            </h1>
            <p className="max-w-[520px] text-xl text-on-dark">
              Upload a photo. AeroID studies the airframe and names the exact variant: a 737-800,
              not just "a Boeing".
            </p>
          </div>

          <div className="flex min-w-0 flex-[1_1_380px] flex-col gap-4 rounded-2xl border border-navy-line bg-navy-2 p-5 sm:p-6">
            <div
              role="button"
              tabIndex={0}
              onClick={onBrowse}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onBrowse();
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
                if (dropped) onDropFile(dropped);
              }}
              className={`flex cursor-pointer flex-col items-center gap-2.5 rounded-xl border-2 border-dashed px-5 py-9 text-center transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal ${
                dragActive ? 'border-signal bg-navy-3' : 'border-[#5e7a96] hover:border-signal'
              }`}
            >
              <svg aria-hidden="true" width="44" height="44" viewBox="0 0 24 24" className="fill-signal">
                <path d={PLANE_PATH} />
              </svg>
              <p className="text-xl font-semibold">Drop a photo here, or tap to choose</p>
              <p className="text-[15px] text-on-dark-muted">
                JPEG, PNG or WebP, up to 10 MB. Pasting a photo also works.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={onBrowse}
                className="inline-flex min-h-12 flex-[1_1_150px] items-center justify-center rounded-[10px] bg-signal px-5 text-[17px] font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                Choose a photo
              </button>
              <button
                type="button"
                onClick={onCamera}
                className="inline-flex min-h-12 flex-[1_1_150px] items-center justify-center rounded-[10px] border border-[#5e7a96] px-5 text-[17px] font-semibold text-white transition-colors hover:border-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
              >
                Use camera
              </button>
            </div>

            {error && (
              <p role="alert" className="text-[15px] font-medium text-[#ffb4ab]">
                {error}
              </p>
            )}
          </div>
        </div>
      </header>

      <section aria-label="Model facts" className="bg-signal px-4 py-5 text-navy sm:px-6 lg:px-8">
        <div className="mx-auto grid max-w-6xl grid-cols-1 gap-x-8 gap-y-3 sm:grid-cols-2">
          <p className="flex items-baseline gap-3 font-medium">
            <b className="font-display text-[44px] font-bold leading-none">
              {health?.num_classes || 100}
            </b>
            aircraft variants recognised
          </p>
          <p className="flex items-baseline gap-3 font-medium">
            <b className="font-display text-[44px] font-bold leading-none">70.9%</b>
            validation accuracy, mean per class
          </p>
        </div>
      </section>

      <section className="px-4 py-14 sm:px-6 lg:px-8">
        <div className="mx-auto flex max-w-6xl flex-col gap-7">
          <h2 className="font-display text-[40px] font-bold uppercase leading-none">How it decides</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="flex flex-col gap-2.5 rounded-[14px] border border-rule bg-surface p-6">
              <p className="font-mono text-[13px] tracking-widest text-ink-muted">01 VISION</p>
              <h3 className="text-xl font-semibold">Looks at the airframe</h3>
              <p className="text-ink-muted">
                A Vision Transformer compares nose, wing, engine and tail shapes against every
                variant it knows.
              </p>
            </div>
            <div className="flex flex-col gap-2.5 rounded-[14px] border border-rule bg-surface p-6">
              <p className="font-mono text-[13px] tracking-widest text-ink-muted">
                02 OCR{!ocrLive && <Soon />}
              </p>
              <h3 className="text-xl font-semibold">Reads the registration</h3>
              <p className="text-ink-muted">
                If the tail number is visible, it is read straight off the fuselage.
              </p>
            </div>
            <div className="flex flex-col gap-2.5 rounded-[14px] border border-rule bg-surface p-6">
              <p className="font-mono text-[13px] tracking-widest text-ink-muted">
                03 REGISTRY{!registryLive && <Soon />}
              </p>
              <h3 className="text-xl font-semibold">Checks the records</h3>
              <p className="text-ink-muted">
                The registration is looked up to see which type that airframe is registered as.
              </p>
            </div>
            <div className="flex flex-col gap-2.5 rounded-[14px] bg-navy p-6 text-white">
              <p className="font-mono text-[13px] tracking-widest text-signal">
                04 VERDICT{!verdictLive && <Soon dark />}
              </p>
              <h3 className="text-xl font-semibold">Weighs the evidence</h3>
              <p className="text-on-dark">
                A language model compares the three and explains the final answer in plain words.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="px-4 pb-16 sm:px-6 lg:px-8">
        <div className="mx-auto flex max-w-6xl flex-col gap-7">
          <h2 className="font-display text-[40px] font-bold uppercase leading-none">
            More than a classifier
          </h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {TILES.map((tile) => (
              <a
                key={tile.route}
                href={tile.path}
                onClick={go(tile.route)}
                className="flex min-h-[170px] flex-col gap-2.5 rounded-[14px] border border-rule bg-surface p-6 text-ink transition-colors hover:border-navy focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                <h3 className="flex flex-wrap items-center font-display text-[28px] font-bold uppercase leading-none">
                  {tile.name}
                </h3>
                <p className="text-ink-muted">{tile.about}</p>
              </a>
            ))}
          </div>
        </div>
      </section>

      <footer className="bg-navy px-4 py-8 text-on-dark sm:px-6 lg:px-8">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-8 gap-y-4">
          <p>Have aircraft photos of your own? They can help train the next model.</p>
          <a
            href="/contribute"
            onClick={go('contribute')}
            className="inline-flex min-h-11 items-center rounded-[10px] bg-signal px-5 font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
          >
            Contribute photos
          </a>
          <p className="basis-full font-mono text-[13px] text-on-dark-muted">HARVARD AC 215 · TEAM 100</p>
        </div>
      </footer>
    </div>
  );
}
