/** The glowing outline of an airport (terminal, parked jet, control towers), drawn as one
 *  line along the bottom of a dark page. Decoration only. */
const OUTLINE =
  'M-3000 300H60V276H130V262H248L250 214L238 202L234 182H244L248 168H272L276 182H286L282 202L270 214L272 262' +
  'H340V236H420C480 190 640 190 700 236H760V262H820V250H880V262H970L1000 205H1022L1030 262H1120V285H1150V300H1178' +
  'L1184 140L1168 124L1160 92H1172L1166 66L1180 54H1196V26H1204V54H1220L1234 66L1228 92H1240L1232 124L1216 140L1222 300H1440';

/** Runway and beacon lights: x, y, colour. */
const LIGHTS: [number, number, string][] = [
  [1200, 20, '#ff6b5e'],
  [260, 160, '#ff6b5e'],
  [90, 120, '#ffc61a'],
  [470, 90, '#7fd1ff'],
  [640, 140, '#ffc61a'],
  [860, 70, '#7fd1ff'],
  [1050, 130, '#ffc61a'],
  [1340, 90, '#7fd1ff'],
];

export function AirportSkyline({ className = '' }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      data-testid="airport-skyline"
      viewBox="0 0 1440 320"
      preserveAspectRatio="xMaxYMax slice"
      className={`pointer-events-none ${className}`}
    >
      <defs>
        <linearGradient id="skyline-line" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="1440" y2="0">
          <stop offset="0" stopColor="#7fd1ff" />
          <stop offset="0.5" stopColor="#d8e85a" />
          <stop offset="0.85" stopColor="#ffc61a" />
          <stop offset="1" stopColor="#7fd1ff" />
        </linearGradient>
      </defs>
      <g fill="none" stroke="url(#skyline-line)" strokeLinejoin="round">
        {/* Wide faint strokes under the thin one make the glow. */}
        <path d={OUTLINE} strokeWidth="16" opacity="0.08" />
        <path d={OUTLINE} strokeWidth="8" opacity="0.18" />
        <path d={OUTLINE} strokeWidth="3" />
      </g>
      {LIGHTS.map(([x, y, colour]) => (
        <circle key={`${x}-${y}`} cx={x} cy={y} r="3" fill={colour} />
      ))}
    </svg>
  );
}
