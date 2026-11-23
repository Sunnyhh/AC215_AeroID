/**
 * The trading cards: one entry per card, with its artwork, the facts on its back and
 * the answers that unlock it.
 *
 * Artwork comes from card-art/ (see card-art/prepare.py). To add a card: prepare its
 * sketch there, import it here and add an entry to CARDS.
 *
 * `unlockedBy` lists the variant names (as the backend reports them in `final.variant`)
 * that earn this card. A card can stand for close relatives that share its look:
 * a 767-300ER photo earns the 767-300 card.
 *
 * The figures are typical published values, rounded. They describe the type in general,
 * not a particular airline's aircraft.
 */
import a220300 from '../assets/cards/A220-300.webp';
import a319 from '../assets/cards/A319.webp';
import a320 from '../assets/cards/A320.webp';
import a320neo from '../assets/cards/A320neo.webp';
import a330200 from '../assets/cards/A330-200.webp';
import a330900 from '../assets/cards/A330-900.webp';
import a340300 from '../assets/cards/A340-300.webp';
import a3501000 from '../assets/cards/A350-1000.webp';
import a350900 from '../assets/cards/A350-900.webp';
import a380 from '../assets/cards/A380.webp';
import b737800 from '../assets/cards/737-800.webp';
import b737max8 from '../assets/cards/737-MAX-8.webp';
import b747400 from '../assets/cards/747-400.webp';
import b7478 from '../assets/cards/747-8.webp';
import b757200 from '../assets/cards/757-200.webp';
import b767300 from '../assets/cards/767-300.webp';
import b777200 from '../assets/cards/777-200.webp';

export type Rarity = 'Common' | 'Uncommon' | 'Rare';

export interface AircraftCard {
  id: string;
  maker: string;
  model: string;
  rarity: Rarity;
  art: string;
  unlockedBy: string[];
  intro: string;
  firstFlight: string;
  length: string;
  wingspan: string;
  range: string;
  seats: string;
  engines: string;
  spot: string;
}

export const CARDS: AircraftCard[] = [
  {
    id: 'A220-300', maker: 'Airbus', model: 'A220-300', rarity: 'Uncommon', art: a220300,
    unlockedBy: ['A220-300'],
    intro: 'Designed by Bombardier as the CSeries and taken over by Airbus in 2018. A small, efficient jet for routes too thin for an A320.',
    firstFlight: '27 Feb 2015', length: '38.7 m', wingspan: '35.1 m', range: 'about 6,300 km', seats: '120 to 150', engines: '2',
    spot: 'A sharply pointed nose with large cockpit windows, and engines that look big for the size of the aircraft.',
  },
  {
    id: 'A319', maker: 'Airbus', model: 'A319', rarity: 'Common', art: a319,
    unlockedBy: ['A319'],
    intro: 'The shortened member of the A320 family, popular on thinner routes and at airports with short runways.',
    firstFlight: '25 Aug 1995', length: '33.8 m', wingspan: '34.1 m', range: 'about 6,900 km', seats: '110 to 140', engines: '2',
    spot: 'An A320 that looks stubby: usually one overwing exit on each side where the A320 has two.',
  },
  {
    id: 'A320', maker: 'Airbus', model: 'A320', rarity: 'Common', art: a320,
    unlockedBy: ['A320'],
    intro: 'The first airliner flown by fly-by-wire with side-sticks, and the start of the family that became the best-selling airliner.',
    firstFlight: '22 Feb 1987', length: '37.6 m', wingspan: '34.1 m', range: 'about 6,100 km', seats: '150 to 180', engines: '2',
    spot: 'Two overwing exits on each side, a rounded nose, and small arrow-shaped fences on the wingtips of older aircraft.',
  },
  {
    id: 'A320neo', maker: 'Airbus', model: 'A320neo', rarity: 'Common', art: a320neo,
    unlockedBy: ['A320neo'],
    intro: 'The "new engine option": the A320 with larger, quieter engines that burn noticeably less fuel.',
    firstFlight: '25 Sep 2014', length: '37.6 m', wingspan: '35.8 m', range: 'about 6,300 km', seats: '150 to 190', engines: '2',
    spot: 'Engines of clearly larger diameter than the classic A320, and tall curved sharklets on the wingtips.',
  },
  {
    id: 'A330-200', maker: 'Airbus', model: 'A330-200', rarity: 'Uncommon', art: a330200,
    unlockedBy: ['A330-200', 'A330-200F'],
    intro: 'The shorter, longer-range A330. Its fuselage is shortened but its tail is taller, to keep it steady.',
    firstFlight: '13 Aug 1997', length: '58.8 m', wingspan: '60.3 m', range: 'about 13,400 km', seats: '210 to 250', engines: '2',
    spot: 'A twin-engine widebody that looks short for the height of its tail, with upturned winglets.',
  },
  {
    id: 'A330-900', maker: 'Airbus', model: 'A330-900', rarity: 'Uncommon', art: a330900,
    unlockedBy: ['A330-900'],
    intro: 'The A330neo: the A330-300 airframe with new engines and a new wingtip borrowed from the A350.',
    firstFlight: '19 Oct 2017', length: '63.7 m', wingspan: '64.0 m', range: 'about 13,300 km', seats: '260 to 300', engines: '2',
    spot: 'The black mask around the cockpit windows and smoothly curved wingtips of an A350, on an A330 body.',
  },
  {
    id: 'A340-300', maker: 'Airbus', model: 'A340-300', rarity: 'Rare', art: a340300,
    unlockedBy: ['A340-300'],
    intro: 'Developed alongside the A330 with four engines for long routes over water. Few remain in airline service.',
    firstFlight: '25 Oct 1991', length: '63.7 m', wingspan: '60.3 m', range: 'about 13,500 km', seats: '250 to 290', engines: '4',
    spot: 'An A330-shaped aircraft with four small engines, two under each wing.',
  },
  {
    id: 'A350-900', maker: 'Airbus', model: 'A350-900', rarity: 'Uncommon', art: a350900,
    unlockedBy: ['A350-900'],
    intro: 'A long-haul twinjet built largely from carbon-fibre composites, designed to compete with the Boeing 787 and 777.',
    firstFlight: '14 Jun 2013', length: '66.8 m', wingspan: '64.8 m', range: 'about 15,000 km', seats: '300 to 350', engines: '2',
    spot: 'A black mask around the cockpit windows, and wingtips that curve smoothly upward.',
  },
  {
    id: 'A350-1000', maker: 'Airbus', model: 'A350-1000', rarity: 'Rare', art: a3501000,
    unlockedBy: ['A350-1000'],
    intro: 'The stretched A350, with more powerful engines and a strengthened landing gear.',
    firstFlight: '24 Nov 2016', length: '73.8 m', wingspan: '64.8 m', range: 'about 16,100 km', seats: '350 to 410', engines: '2',
    spot: 'An A350 with six wheels on each main landing gear, where the A350-900 has four.',
  },
  {
    id: 'A380', maker: 'Airbus', model: 'A380', rarity: 'Rare', art: a380,
    unlockedBy: ['A380'],
    intro: 'The largest passenger airliner ever built, with two full decks running the length of the fuselage. Production ended in 2021.',
    firstFlight: '27 Apr 2005', length: '72.7 m', wingspan: '79.8 m', range: 'about 14,800 km', seats: 'about 525', engines: '4',
    spot: 'Two rows of windows from nose to tail and four engines. Nothing else looks like it.',
  },
  {
    id: '737-800', maker: 'Boeing', model: '737-800', rarity: 'Common', art: b737800,
    unlockedBy: ['737-800', '737-800F'],
    intro: 'The best-selling member of the 737 Next Generation family and a mainstay of short-haul fleets worldwide.',
    firstFlight: '31 Jul 1997', length: '39.5 m', wingspan: '35.8 m', range: 'about 5,400 km', seats: '162 to 189', engines: '2',
    spot: 'Engines with flattened undersides, a pointed nose and no doors covering the main wheels.',
  },
  {
    id: '737-MAX-8', maker: 'Boeing', model: '737 MAX 8', rarity: 'Uncommon', art: b737max8,
    unlockedBy: ['737 MAX 8'],
    intro: 'The 737-800 re-engined: larger engines mounted further forward, and a new split wingtip.',
    firstFlight: '29 Jan 2016', length: '39.5 m', wingspan: '35.9 m', range: 'about 6,500 km', seats: '162 to 178', engines: '2',
    spot: 'Winglets that split to point both up and down, and sawtooth chevrons on the back of the engines.',
  },
  {
    id: '747-400', maker: 'Boeing', model: '747-400', rarity: 'Rare', art: b747400,
    unlockedBy: ['747-400', '747-400F'],
    intro: 'The most numerous version of the "Queen of the Skies", and the first 747 flown by a crew of two.',
    firstFlight: '29 Apr 1988', length: '70.7 m', wingspan: '64.4 m', range: 'about 13,400 km', seats: 'about 416', engines: '4',
    spot: 'The upper-deck hump over the front of the fuselage, four engines, and winglets.',
  },
  {
    id: '747-8', maker: 'Boeing', model: '747-8', rarity: 'Rare', art: b7478,
    unlockedBy: ['747-8I', '747-8F'],
    intro: 'The last and longest 747, with a new wing and the engines developed for the 787. Most were built as freighters.',
    firstFlight: '8 Feb 2010', length: '76.3 m', wingspan: '68.4 m', range: 'about 14,300 km', seats: 'about 410', engines: '4',
    spot: 'A 747 with raked wingtips and no winglets, and chevrons on the back of the engines.',
  },
  {
    id: '757-200', maker: 'Boeing', model: '757-200', rarity: 'Uncommon', art: b757200,
    unlockedBy: ['757-200', '757-200F'],
    intro: 'A powerful narrowbody known for steep climbs and transatlantic range. Production ended in 2004.',
    firstFlight: '19 Feb 1982', length: '47.3 m', wingspan: '38.0 m', range: 'about 7,200 km', seats: 'about 200', engines: '2',
    spot: 'A long, slim fuselage standing high on tall landing gear, with a narrow pointed nose.',
  },
  {
    id: '767-300', maker: 'Boeing', model: '767-300', rarity: 'Uncommon', art: b767300,
    unlockedBy: ['767-300', '767-300ER', '767-300F'],
    intro: 'A mid-size widebody that opened up long twin-engine routes across the Atlantic, now common as a freighter.',
    firstFlight: '30 Jan 1986', length: '54.9 m', wingspan: '47.6 m', range: 'about 11,000 km', seats: '218 to 269', engines: '2',
    spot: 'A twin-engine widebody whose main landing gear tilts forward as it hangs before touchdown.',
  },
  {
    id: '777-200', maker: 'Boeing', model: '777-200', rarity: 'Uncommon', art: b777200,
    unlockedBy: ['777-200', '777-200ER', '777-200LR'],
    intro: 'The first airliner designed entirely on computer, and for years the largest twinjet in the world.',
    firstFlight: '12 Jun 1994', length: '63.7 m', wingspan: '60.9 m', range: 'about 9,700 km', seats: '305 to 440', engines: '2',
    spot: 'Six wheels on each main landing gear and a flattened, blade-like tail cone.',
  },
];

/** The card a variant name earns, or null when there is no card for it yet. */
export function cardForVariant(variant: string | null | undefined): AircraftCard | null {
  if (!variant) return null;
  return CARDS.find((card) => card.unlockedBy.includes(variant)) ?? null;
}
