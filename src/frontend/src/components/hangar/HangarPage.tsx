import { useState } from 'react';
import { CARDS, type AircraftCard } from '../../data/cards';
import type { CollectedCard, Collection } from '../../hooks/useHangar';

interface HangarPageProps {
  collection: Collection;
  onGoIdentify: () => void;
  onClear: () => void;
}

function cardNumber(card: AircraftCard): string {
  return String(CARDS.indexOf(card) + 1).padStart(3, '0');
}

function spottedOn(collected: CollectedCard): string {
  return new Date(collected.unlockedAt).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

/** The sketch is white lines on black; "screen" blending lets the card colour show through. */
function Art({ card, className = '' }: { card: AircraftCard; className?: string }) {
  return (
    <img
      src={card.art}
      alt={`Line sketch of the ${card.maker} ${card.model}`}
      className={`w-full object-contain mix-blend-screen ${className}`}
    />
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-[10px] bg-canvas px-3 py-2">
      <p className="font-mono text-[11px] tracking-wider text-ink-muted">{label}</p>
      <p className="text-[15px] font-semibold">{value}</p>
    </div>
  );
}

/** The large card: front and back are two faces of one element that turns over. */
function FlipCard({
  card,
  collected,
  flipped,
}: {
  card: AircraftCard;
  collected: CollectedCard;
  flipped: boolean;
}) {
  const face = 'absolute inset-0 rounded-[20px] [backface-visibility:hidden]';
  return (
    <div className="h-[540px] [perspective:1400px]">
      <div
        className={`relative h-full transition-transform duration-500 [transform-style:preserve-3d] ${
          flipped ? '[transform:rotateY(180deg)]' : ''
        }`}
      >
        {/* Front */}
        <div
          aria-hidden={flipped}
          className={`${face} flex flex-col gap-3 border-4 border-signal bg-navy p-4 text-white`}
        >
          <div className="flex items-center justify-between font-mono text-[13px]">
            <span className="text-signal">{card.rarity.toUpperCase()}</span>
            <span className="text-on-dark-muted">
              No. {cardNumber(card)} / {String(CARDS.length).padStart(3, '0')}
            </span>
          </div>
          <div className="flex flex-1 items-center rounded-xl bg-navy-2 px-2">
            <Art card={card} />
          </div>
          <div>
            <p className="text-[15px] font-medium text-on-dark">{card.maker}</p>
            <p className="font-display text-[52px] font-bold uppercase leading-none">{card.model}</p>
          </div>
          <div className="flex items-center justify-between border-t border-navy-line pt-3 font-mono text-[13px] text-on-dark-muted">
            <span>SPOTTED {spottedOn(collected).toUpperCase()}</span>
            <span>{collected.registration ?? collected.variant}</span>
          </div>
        </div>

        {/* Back */}
        <div
          aria-hidden={!flipped}
          className={`${face} flex flex-col gap-3 border-4 border-navy bg-surface p-5 [transform:rotateY(180deg)]`}
        >
          <p className="font-display text-[30px] font-bold uppercase leading-none">
            {card.maker} {card.model}
          </p>
          <p className="text-[15px] leading-snug text-ink-secondary">{card.intro}</p>
          <div className="grid grid-cols-2 gap-2">
            <Fact label="FIRST FLIGHT" value={card.firstFlight} />
            <Fact label="ENGINES" value={card.engines} />
            <Fact label="LENGTH" value={card.length} />
            <Fact label="WINGSPAN" value={card.wingspan} />
            <Fact label="RANGE" value={card.range} />
            <Fact label="TYPICAL SEATS" value={card.seats} />
          </div>
          <div className="mt-auto rounded-[10px] bg-signal px-3.5 py-2.5 text-navy">
            <p className="font-mono text-[11px] tracking-wider">HOW TO SPOT IT</p>
            <p className="text-[15px] font-medium leading-snug">{card.spot}</p>
          </div>
        </div>
      </div>
    </div>
  );
}

/** The visitor's collection of aircraft trading cards. */
export function HangarPage({ collection, onGoIdentify, onClear }: HangarPageProps) {
  const owned = CARDS.filter((card) => collection[card.id]);
  const missing = CARDS.filter((card) => !collection[card.id]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [flipped, setFlipped] = useState(false);

  // The newest card is shown first, until the visitor picks another.
  const newest = [...owned].sort((a, b) =>
    collection[b.id].unlockedAt.localeCompare(collection[a.id].unlockedAt),
  )[0];
  const featured = owned.find((card) => card.id === selectedId) ?? newest ?? null;
  const share = Math.round((owned.length / CARDS.length) * 100);

  const identifyButton = (
    <button
      type="button"
      onClick={onGoIdentify}
      className="inline-flex min-h-12 items-center self-start rounded-[10px] bg-signal px-6 text-[17px] font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
    >
      Identify a plane to unlock {owned.length ? 'more' : 'your first card'}
    </button>
  );

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-8 px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="space-y-2">
          <h1 className="font-display text-6xl font-bold uppercase leading-none">Your hangar</h1>
          <p className="text-lg text-ink-muted">
            Identify an aircraft to unlock its card. Tap a card to bring it forward, then flip it.
          </p>
        </div>
        <div className="min-w-[220px] flex-[0_1_320px] space-y-2">
          <div className="flex justify-between font-semibold">
            <span>
              {owned.length} of {CARDS.length} collected
            </span>
            <span className="font-mono text-sm text-ink-muted">{share}%</span>
          </div>
          <div
            role="progressbar"
            aria-label="Cards collected"
            aria-valuemin={0}
            aria-valuemax={CARDS.length}
            aria-valuenow={owned.length}
            className="h-3 rounded-full bg-rule"
          >
            <div className="h-3 rounded-full bg-navy" style={{ width: `${share}%` }} />
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-start gap-10">
        {/* The featured card */}
        <div className="flex min-w-[280px] flex-[0_1_380px] flex-col gap-4">
          {featured ? (
            <>
              <FlipCard card={featured} collected={collection[featured.id]} flipped={flipped} />
              <button
                type="button"
                onClick={() => setFlipped((now) => !now)}
                className="min-h-12 rounded-[10px] bg-navy text-[17px] font-semibold text-white transition-colors hover:bg-navy-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                {flipped ? 'Show the front' : 'Flip card'}
              </button>
            </>
          ) : (
            <div className="flex h-[540px] flex-col justify-center gap-4 rounded-[20px] border-2 border-dashed border-rule-strong p-8">
              <p className="font-display text-4xl font-bold uppercase leading-none">No cards yet</p>
              <p className="text-ink-muted">
                Each aircraft type you identify adds its card here, with a sketch on the front and
                its story on the back.
              </p>
              {identifyButton}
            </div>
          )}
        </div>

        {/* The collection */}
        <div className="flex min-w-0 flex-[999_1_480px] flex-col gap-4">
          {owned.length > 0 && (
            <>
              <h2 className="font-mono text-[13px] tracking-widest text-ink-muted">COLLECTED</h2>
              <ul className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-3.5">
                {owned.map((card) => (
                  <li key={card.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedId(card.id);
                        setFlipped(false);
                      }}
                      aria-pressed={featured?.id === card.id}
                      aria-label={`Show the ${card.maker} ${card.model} card`}
                      className={`flex h-[190px] w-full flex-col gap-1.5 rounded-[14px] border-4 bg-navy p-3 text-left text-white transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                        featured?.id === card.id ? 'border-signal' : 'border-navy hover:border-navy-line'
                      }`}
                    >
                      <span className="font-mono text-[11px] text-signal">{card.rarity.toUpperCase()}</span>
                      <span className="flex flex-1 items-center rounded-lg bg-navy-2 px-1">
                        <Art card={card} />
                      </span>
                      <span className="text-[13px] text-on-dark">{card.maker}</span>
                      <span className="font-display text-2xl font-bold uppercase leading-none">{card.model}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}

          {missing.length > 0 && (
            <>
              <h2 className="mt-2 font-mono text-[13px] tracking-widest text-ink-muted">STILL TO FIND</h2>
              <ul className="grid grid-cols-[repeat(auto-fill,minmax(150px,1fr))] gap-3.5">
                {missing.map((card) => (
                  <li
                    key={card.id}
                    className="flex h-[120px] flex-col items-center justify-center gap-2 rounded-[14px] border-2 border-dashed border-rule-strong px-2 text-center text-ink-muted"
                  >
                    <svg
                      aria-hidden="true"
                      width="24"
                      height="24"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <rect x="5" y="11" width="14" height="9" rx="2" />
                      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
                    </svg>
                    <span className="text-[15px] font-medium">
                      {card.maker} {card.model}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}

          <div className="mt-2 flex flex-wrap items-center gap-x-6 gap-y-3">
            {owned.length > 0 && identifyButton}
            {owned.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  if (window.confirm('Remove every card from your hangar on this device?')) onClear();
                }}
                className="min-h-11 text-sm text-ink-muted underline hover:text-ink"
              >
                Empty my hangar
              </button>
            )}
          </div>
          <p className="text-sm text-ink-muted">
            Your collection is kept in this browser, so it stays on this device.
          </p>
        </div>
      </div>
    </div>
  );
}
