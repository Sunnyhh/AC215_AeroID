/**
 * Structured visual identification cues for all 16 multi-variant families
 * in the 100-class FGVC-Aircraft taxonomy.
 *
 * Sources (overall fuselage length & exit layouts, rounded to 0.1 m):
 *   - Airbus Aircraft Characteristics for Airport and Maintenance Planning (A320, A330, A340)
 *   - Boeing Airplane Characteristics for Airport Planning (737, 747, 757, 767, 777, MD-80)
 *   - Embraer Airport Planning Manuals (E-Jet 170/190/195, ERJ 135/145)
 *   - Bombardier / De Havilland Canada Airport Planning Manuals (CRJ-700/900, Dash 8)
 *   - BAE Systems BAe 146 / Avro RJ technical specifications (146-200: 28.60 m; 146-300: 30.99 m)
 *   - Gulfstream GIV / GV specifications & Textron Aviation Cessna Citation 525 / 560 specs
 */

export interface VariantCue {
  variant: string;
  lengthM: number;
  lengthLabel: string;
  fullDoors: number;
  overwingExits: number;
  upperDeck?: 'short' | 'stretched';
  cue: string;
}

export interface FamilyGuide {
  title: string;
  sourceNote: string;
  variants: VariantCue[];
}

export const GUIDE_SOURCE_NOTE =
  'Lengths & exit counts: manufacturer Airport Planning Manuals (Airbus, Boeing, Embraer, Bombardier, BAE Systems).';

const FAMILY_GUIDES: Record<string, FamilyGuide> = {
  A320: {
    title: 'Airbus A320 family',
    sourceNote: 'Airbus Airport Characteristics (ACAP)',
    variants: [
      {
        variant: 'A318',
        lengthM: 31.4,
        lengthLabel: '31.4 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: '1 overwing exit; tall fin relative to short fuselage',
      },
      {
        variant: 'A319',
        lengthM: 33.8,
        lengthLabel: '33.8 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: '1 overwing exit (2 on high-density); short forward cabin',
      },
      {
        variant: 'A320',
        lengthM: 37.6,
        lengthLabel: '37.6 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: '2 overwing exits; balanced fuselage ahead of and behind wing',
      },
      {
        variant: 'A321',
        lengthM: 44.5,
        lengthLabel: '44.5 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: '4 full-size doors per side; no small overwing hatches',
      },
    ],
  },
  'Boeing 737': {
    title: 'Boeing 737 family',
    sourceNote: 'Boeing Airport Planning Manual (D6-58325)',
    variants: [
      {
        variant: '737-200',
        lengthM: 30.5,
        lengthLabel: '30.5 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'Original: long narrow JT8D engines integrated into wing',
      },
      {
        variant: '737-500',
        lengthM: 31.0,
        lengthLabel: '31.0 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'Classic: shortest CFM56 model; 1 overwing exit',
      },
      {
        variant: '737-300',
        lengthM: 33.4,
        lengthLabel: '33.4 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'Classic: flattened CFM56 cowling; 1 overwing exit',
      },
      {
        variant: '737-400',
        lengthM: 36.5,
        lengthLabel: '36.5 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: 'Classic: stretched fuselage; 2 overwing exits',
      },
      {
        variant: '737-600',
        lengthM: 31.2,
        lengthLabel: '31.2 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'NG: shortest NG, larger tail, 1 overwing exit',
      },
      {
        variant: '737-700',
        lengthM: 33.6,
        lengthLabel: '33.6 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'NG: 1 overwing exit; shorter forward cabin, often winglets',
      },
      {
        variant: '737-800',
        lengthM: 39.5,
        lengthLabel: '39.5 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: 'NG: 2 overwing exits; long fuselage with blended/split winglets',
      },
      {
        variant: '737-900',
        lengthM: 42.1,
        lengthLabel: '42.1 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: 'NG: 2 overwing exits (mid-aft door on ER); longest rear overhang',
      },
    ],
  },
  'Boeing 747': {
    title: 'Boeing 747 family',
    sourceNote: 'Boeing Airport Planning Manual (D6-58326)',
    variants: [
      {
        variant: '747-100',
        lengthM: 70.7,
        lengthLabel: '70.7 m',
        fullDoors: 5,
        overwingExits: 0,
        upperDeck: 'short',
        cue: 'Short upper deck (3–10 windows); no winglets',
      },
      {
        variant: '747-200',
        lengthM: 70.7,
        lengthLabel: '70.7 m',
        fullDoors: 5,
        overwingExits: 0,
        upperDeck: 'short',
        cue: 'Short upper deck (typically 10 windows); no winglets',
      },
      {
        variant: '747-300',
        lengthM: 70.7,
        lengthLabel: '70.7 m',
        fullDoors: 5,
        overwingExits: 0,
        upperDeck: 'stretched',
        cue: 'Stretched upper deck; straight wingtips (no winglets)',
      },
      {
        variant: '747-400',
        lengthM: 70.7,
        lengthLabel: '70.7 m',
        fullDoors: 5,
        overwingExits: 0,
        upperDeck: 'stretched',
        cue: 'Stretched upper deck + prominent canted winglets',
      },
    ],
  },
  A330: {
    title: 'Airbus A330 family',
    sourceNote: 'Airbus Airport Characteristics (ACAP)',
    variants: [
      {
        variant: 'A330-200',
        lengthM: 58.8,
        lengthLabel: '58.8 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: 'Shorter fuselage with noticeably taller vertical stabilizer',
      },
      {
        variant: 'A330-300',
        lengthM: 63.7,
        lengthLabel: '63.7 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: 'Longer fuselage; 4 full-size doors evenly spaced per side',
      },
    ],
  },
  A340: {
    title: 'Airbus A340 family',
    sourceNote: 'Airbus Airport Characteristics (ACAP)',
    variants: [
      {
        variant: 'A340-200',
        lengthM: 59.4,
        lengthLabel: '59.4 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: '4 small CFM56 engines; shortest fuselage',
      },
      {
        variant: 'A340-300',
        lengthM: 63.7,
        lengthLabel: '63.7 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: '4 small CFM56 engines; 2-wheel center landing gear',
      },
      {
        variant: 'A340-500',
        lengthM: 67.9,
        lengthLabel: '67.9 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: 'Larger Trent 500 engines; 4-wheel center bogie',
      },
      {
        variant: 'A340-600',
        lengthM: 75.4,
        lengthLabel: '75.4 m',
        fullDoors: 4,
        overwingExits: 1,
        cue: 'Very long narrow fuselage; large Trent 500 engines',
      },
    ],
  },
  'Boeing 757': {
    title: 'Boeing 757 family',
    sourceNote: 'Boeing Airport Planning Manual (D6-58327)',
    variants: [
      {
        variant: '757-200',
        lengthM: 47.3,
        lengthLabel: '47.3 m',
        fullDoors: 3,
        overwingExits: 2,
        cue: '4 full doors, or 3 full doors + 2 overwing exits',
      },
      {
        variant: '757-300',
        lengthM: 54.5,
        lengthLabel: '54.5 m',
        fullDoors: 4,
        overwingExits: 2,
        cue: 'Very long stretched fuselage; 4 full doors + 2 overwing exits',
      },
    ],
  },
  'Boeing 767': {
    title: 'Boeing 767 family',
    sourceNote: 'Boeing Airport Planning Manual (D6-58328)',
    variants: [
      {
        variant: '767-200',
        lengthM: 48.5,
        lengthLabel: '48.5 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'Compact widebody; 1 overwing exit per side',
      },
      {
        variant: '767-300',
        lengthM: 54.9,
        lengthLabel: '54.9 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: 'Stretched fuselage; 2 overwing exits (or mid-cabin door)',
      },
      {
        variant: '767-400',
        lengthM: 61.4,
        lengthLabel: '61.4 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: 'Longest stretch; raked wingtips (no winglets)',
      },
    ],
  },
  'Boeing 777': {
    title: 'Boeing 777 family',
    sourceNote: 'Boeing Airport Planning Manual (D6-58329)',
    variants: [
      {
        variant: '777-200',
        lengthM: 63.7,
        lengthLabel: '63.7 m',
        fullDoors: 4,
        overwingExits: 0,
        cue: '4 full-size cabin doors per side',
      },
      {
        variant: '777-300',
        lengthM: 73.9,
        lengthLabel: '73.9 m',
        fullDoors: 5,
        overwingExits: 0,
        cue: '5 full-size cabin doors per side; tail skid under rear fuselage',
      },
    ],
  },
  'BAE 146': {
    title: 'BAe 146 family',
    sourceNote: 'BAE Systems BAe 146 technical specs',
    variants: [
      {
        variant: 'BAE 146-200',
        lengthM: 28.6,
        lengthLabel: '28.6 m',
        fullDoors: 2,
        overwingExits: 0,
        cue: 'High-wing quad-jet; ~17 cabin windows per side',
      },
      {
        variant: 'BAE 146-300',
        lengthM: 31.0,
        lengthLabel: '31.0 m',
        fullDoors: 2,
        overwingExits: 0,
        cue: 'Stretched fuselage; ~20 cabin windows per side',
      },
    ],
  },
  'CRJ-700': {
    title: 'Bombardier CRJ family',
    sourceNote: 'Bombardier CRJ Airport Planning Manual',
    variants: [
      {
        variant: 'CRJ-700',
        lengthM: 32.5,
        lengthLabel: '32.5 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: '1 overwing exit per side; shorter aft fuselage',
      },
      {
        variant: 'CRJ-900',
        lengthM: 36.2,
        lengthLabel: '36.2 m',
        fullDoors: 1,
        overwingExits: 2,
        cue: '2 overwing exits per side; noticeably longer stretch',
      },
    ],
  },
  'Cessna Citation': {
    title: 'Cessna Citation family',
    sourceNote: 'Textron Aviation Citation specifications',
    variants: [
      {
        variant: 'Cessna 525',
        lengthM: 14.5,
        lengthLabel: '13.0–15.6 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: 'CJ series: T-tail and straight laminar-flow wing',
      },
      {
        variant: 'Cessna 560',
        lengthM: 14.9,
        lengthLabel: '14.9 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: 'Citation V/Ultra/Encore: cruciform tail, wider cabin',
      },
    ],
  },
  'Dash 8': {
    title: 'De Havilland Dash 8 family',
    sourceNote: 'De Havilland Canada Dash 8 Airport Planning Manual',
    variants: [
      {
        variant: 'DHC-8-100',
        lengthM: 22.3,
        lengthLabel: '22.3 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: 'Short twin-turboprop; ~10–11 cabin windows per side',
      },
      {
        variant: 'DHC-8-300',
        lengthM: 25.7,
        lengthLabel: '25.7 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: 'Stretched fuselage; ~13–14 cabin windows per side',
      },
    ],
  },
  'Embraer E-Jet': {
    title: 'Embraer E-Jet family',
    sourceNote: 'Embraer E-Jet Airport Planning Manual',
    variants: [
      {
        variant: 'E-170',
        lengthM: 29.9,
        lengthLabel: '29.9 m',
        fullDoors: 2,
        overwingExits: 0,
        cue: 'Compact fuselage; no overwing exits',
      },
      {
        variant: 'E-190',
        lengthM: 36.2,
        lengthLabel: '36.2 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'Larger wing and CF34-10E engines; 1 overwing exit',
      },
      {
        variant: 'E-195',
        lengthM: 38.7,
        lengthLabel: '38.7 m',
        fullDoors: 2,
        overwingExits: 1,
        cue: 'Longest stretch forward and aft of wing; 1 overwing exit',
      },
    ],
  },
  'Embraer ERJ 145': {
    title: 'Embraer ERJ 145 family',
    sourceNote: 'Embraer ERJ Airport Planning Manual',
    variants: [
      {
        variant: 'ERJ 135',
        lengthM: 26.3,
        lengthLabel: '26.3 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: 'Short regional fuselage (~12 windows ahead of exit)',
      },
      {
        variant: 'ERJ 145',
        lengthM: 29.9,
        lengthLabel: '29.9 m',
        fullDoors: 1,
        overwingExits: 1,
        cue: 'Longer stretch (~16 windows ahead of overwing exit)',
      },
    ],
  },
  Gulfstream: {
    title: 'Gulfstream family',
    sourceNote: 'Gulfstream Aerospace specifications',
    variants: [
      {
        variant: 'Gulfstream IV',
        lengthM: 26.9,
        lengthLabel: '26.9 m',
        fullDoors: 1,
        overwingExits: 2,
        cue: '6 oval cabin windows per side; smaller Rolls-Royce Tay engines',
      },
      {
        variant: 'Gulfstream V',
        lengthM: 29.4,
        lengthLabel: '29.4 m',
        fullDoors: 1,
        overwingExits: 2,
        cue: '6 larger oval windows; larger BR710 engines and wider wingspan',
      },
    ],
  },
  'MD-80': {
    title: 'McDonnell Douglas MD-80 family',
    sourceNote: 'Boeing / McDonnell Douglas Airport Planning Manual',
    variants: [
      {
        variant: 'MD-87',
        lengthM: 39.8,
        lengthLabel: '39.8 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: 'Shortened fuselage with taller vertical tail fin',
      },
      {
        variant: 'MD-80',
        lengthM: 45.1,
        lengthLabel: '45.1 m',
        fullDoors: 2,
        overwingExits: 2,
        cue: 'Long slender rear-engine fuselage; 2 overwing exits',
      },
    ],
  },
};

export function getFamilyGuide(family: string | null | undefined): FamilyGuide | null {
  if (!family) return null;
  return FAMILY_GUIDES[family] ?? null;
}

/**
 * For large families (e.g., 8-variant Boeing 737), select up to 4 most relevant variants
 * for compact default display.
 */
export function selectRelevantVariants(
  guide: FamilyGuide,
  candidateVariants: string[],
): VariantCue[] {
  if (guide.variants.length <= 4) return guide.variants;
  const candidateSet = new Set(candidateVariants);
  const matched = guide.variants.filter((v) => candidateSet.has(v.variant));

  const ngSet = new Set(['737-600', '737-700', '737-800', '737-900']);
  const hasNg = candidateVariants.some((v) => ngSet.has(v));
  if (hasNg) {
    const core = guide.variants.filter(
      (v) =>
        candidateSet.has(v.variant) ||
        v.variant === '737-700' ||
        v.variant === '737-800' ||
        v.variant === '737-900',
    );
    return core.slice(0, 4);
  }
  if (matched.length >= 2) return matched.slice(0, 4);
  return guide.variants.slice(-4);
}
