import { useState } from 'react';
import { newGame, type AeroIdAnswer, type PlayRound } from '../../data/playRounds';
import { AirportSkyline } from '../layout/AirportSkyline';

interface PlayPageProps {
  /** The photos to draw from; the CC0 set unless given. */
  pool?: PlayRound[];
  onGoIdentify: () => void;
}

const BUTTON =
  'inline-flex min-h-12 items-center justify-center rounded-[10px] bg-signal px-6 text-[17px] font-semibold text-navy transition-colors hover:bg-signal-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white';

function Mark({ right }: { right: boolean }) {
  return (
    <span className={`font-semibold ${right ? 'text-emerald-300' : 'text-[#ffb4ab]'}`}>
      {right ? '✓ Right' : '✗ Wrong'}
    </span>
  );
}

/** How AeroID reached its answer: the picture alone, the registration, then the verdict. */
function AeroIdSteps({ aeroid }: { aeroid: AeroIdAnswer }) {
  const registration = aeroid.registration
    ? `${aeroid.registration}${aeroid.registryType ? `, listed as ${aeroid.registryType}` : ', no record found'}`
    : 'None readable';
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[15px]">
      <dt className="text-on-dark-muted">Photo alone</dt>
      <dd>
        {aeroid.photoGuess} ({Math.round(aeroid.photoConfidence * 100)}%)
      </dd>
      <dt className="text-on-dark-muted">Registration</dt>
      <dd>{registration}</dd>
      <dt className="text-on-dark-muted">Final answer</dt>
      <dd className="font-semibold">{aeroid.answer}</dd>
    </dl>
  );
}

function verdict(you: number, aeroid: number): string {
  if (you > aeroid) return 'You beat the model';
  if (you < aeroid) return 'AeroID wins';
  return "It's a draw";
}

/** "Beat the model": the visitor and AeroID name the same aircraft, photo by photo. */
export function PlayPage({ pool, onGoIdentify }: PlayPageProps) {
  const [rounds, setRounds] = useState(() => newGame(pool));
  const [index, setIndex] = useState(0);
  const [picks, setPicks] = useState<string[]>([]);

  const finished = index >= rounds.length;
  const round = finished ? null : rounds[index];
  const picked = picks[index];
  const you = picks.filter((pick, i) => pick === rounds[i].answer).length;
  const aeroid = picks.filter((_, i) => rounds[i].aeroid.correct).length;

  const restart = () => {
    setRounds(newGame(pool));
    setIndex(0);
    setPicks([]);
  };

  return (
    <section className="relative isolate min-h-[calc(100vh-3.5rem)] overflow-hidden bg-navy pb-44 pt-8 text-white">
      <AirportSkyline className="absolute inset-x-0 bottom-0 -z-10 h-44 w-full overflow-visible" />
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-3">
          <div>
            <p className="font-mono text-[13px] tracking-widest text-signal">
              {finished ? 'FINAL SCORE' : `PHOTO ${index + 1} OF ${rounds.length}`}
            </p>
            <h1 className="font-display text-5xl font-bold uppercase leading-none sm:text-6xl">
              {finished ? verdict(you, aeroid) : 'Beat the model'}
            </h1>
          </div>
          <p aria-label={`Score: you ${you}, AeroID ${aeroid}`} className="font-display text-3xl font-bold uppercase">
            You <span className="text-signal">{you}</span> : <span className="text-signal">{aeroid}</span> AeroID
          </p>
        </div>

        {round ? (
          <div className="grid items-start gap-6 lg:grid-cols-2">
            <figure>
              <img
                src={round.src}
                alt="The aircraft to identify"
                className="aspect-[4/3] w-full rounded-2xl bg-navy-2 object-contain"
              />
              <figcaption className="mt-2 text-sm text-on-dark-muted">
                {picked ? (
                  <a href={round.source} target="_blank" rel="noreferrer" className="underline hover:text-white">
                    Photo: {round.credit}
                  </a>
                ) : (
                  `Photo: ${round.credit}`
                )}
              </figcaption>
            </figure>

            <div className="flex flex-col gap-3">
              <h2 className="text-xl font-semibold">Which aircraft is this?</h2>
              {round.choices.map((choice) => {
                const isAnswer = picked && choice === round.answer;
                const isMiss = picked === choice && !isAnswer;
                return (
                  <button
                    key={choice}
                    type="button"
                    disabled={Boolean(picked)}
                    onClick={() => setPicks([...picks, choice])}
                    className={`flex min-h-12 items-center justify-between rounded-[10px] border px-4 text-left text-[17px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal ${
                      isAnswer
                        ? 'border-emerald-300 bg-emerald-900'
                        : isMiss
                          ? 'border-[#ffb4ab] bg-red-950'
                          : 'border-[#5e7a96] bg-navy-2 enabled:hover:border-signal disabled:text-on-dark-muted'
                    }`}
                  >
                    {choice}
                    {isAnswer && <span aria-hidden="true">✓</span>}
                    {isMiss && <span aria-hidden="true">✗</span>}
                  </button>
                );
              })}

              <div role="status">
                {picked && (
                  <div className="flex flex-col gap-3 rounded-2xl border border-navy-line bg-navy-2 p-5">
                    <p className="flex justify-between gap-4">
                      <span>You</span>
                      <Mark right={picked === round.answer} />
                    </p>
                    <p className="flex justify-between gap-4 border-t border-navy-line pt-3">
                      <span>AeroID</span>
                      <Mark right={round.aeroid.correct} />
                    </p>
                    <AeroIdSteps aeroid={round.aeroid} />
                  </div>
                )}
              </div>
              {picked && (
                <button type="button" autoFocus onClick={() => setIndex(index + 1)} className={BUTTON}>
                  {index + 1 < rounds.length ? 'Next photo' : 'See the result'}
                </button>
              )}
            </div>
          </div>
        ) : (
          <>
            <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {rounds.map((item, i) => (
                <li key={item.photo} className="flex flex-col gap-1 rounded-2xl border border-navy-line bg-navy-2 p-3">
                  <img src={item.src} alt="" className="aspect-[4/3] w-full rounded-lg object-cover" />
                  <p className="mt-1 font-semibold">{item.answer}</p>
                  <p className="flex justify-between text-[15px]">
                    You <Mark right={picks[i] === item.answer} />
                  </p>
                  <p className="flex justify-between text-[15px]">
                    AeroID <Mark right={item.aeroid.correct} />
                  </p>
                </li>
              ))}
            </ol>
            <div className="flex flex-wrap gap-3">
              <button type="button" autoFocus onClick={restart} className={BUTTON}>
                Play again
              </button>
              <button
                type="button"
                onClick={onGoIdentify}
                className="inline-flex min-h-12 items-center rounded-[10px] border border-[#5e7a96] bg-navy px-6 text-[17px] font-semibold text-white transition-colors hover:border-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal"
              >
                Identify your own photo
              </button>
            </div>
          </>
        )}
        <p className="text-sm text-on-dark-muted">
          AeroID's answers were recorded in advance from the live app, using the same photos.
        </p>
      </div>
    </section>
  );
}
