import data from './playRounds.json';

/** What AeroID said about a photo, recorded by play-photos/record.py. */
export interface AeroIdAnswer {
  answer: string;
  correct: boolean;
  photoGuess: string; // the classifier's guess from the picture alone
  photoConfidence: number;
  registration: string | null; // read off the fuselage
  registryType: string | null; // the type the registry lists for that registration
}

/** A round as it is stored, before it is known where its photo is served. */
export interface StoredRound {
  photo: string;
  variant: string;
  answer: string;
  others: string[];
  license: string;
  source: string;
  aeroid: AeroIdAnswer;
}

export interface PlayRound extends StoredRound {
  src: string; // the photo's address
  credit: string;
}

export const ROUNDS_PER_GAME = 5;
export const PLAY_ROUNDS: PlayRound[] = (data.rounds as StoredRound[]).map((round) => ({
  ...round,
  src: `/play-photos/${round.photo}`,
  credit: `Wikimedia Commons, ${round.license}`,
}));

export function shuffle<T>(items: readonly T[]): T[] {
  const mixed = [...items];
  for (let i = mixed.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [mixed[i], mixed[j]] = [mixed[j], mixed[i]];
  }
  return mixed;
}

/** One game: a few rounds in random order, each with its choices mixed. */
export function newGame(pool: PlayRound[] = PLAY_ROUNDS): (PlayRound & { choices: string[] })[] {
  return shuffle(pool)
    .slice(0, ROUNDS_PER_GAME)
    .map((round) => ({ ...round, choices: shuffle([round.answer, ...round.others]) }));
}
