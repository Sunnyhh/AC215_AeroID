import type { VariantCue } from '../../data/familyGuides';

interface FuselageScaleBarProps {
  cue: VariantCue;
  maxLengthM: number;
  highlighted: boolean;
}

/**
 * Draws a proportional schematic fuselage bar scaled to `lengthM / maxLengthM`
 * with vertical ticks for full cabin doors, small square notches for overwing exits,
 * and an upper-deck hump marker for Boeing 747 variants.
 */
export function FuselageScaleBar({ cue, maxLengthM, highlighted }: FuselageScaleBarProps) {
  const maxW = 156;
  const barW = Math.max(48, Math.round((cue.lengthM / Math.max(1, maxLengthM)) * maxW));
  const y = 11;
  const h = 9;
  const fill = highlighted ? '#0f4c81' : '#b7b3a6';
  const tickColor = '#ffffff';

  // Compute full-door X positions along the fuselage (left = nose, right = tail)
  const doorPositions: number[] = [];
  if (cue.fullDoors === 1) {
    doorPositions.push(barW * 0.16);
  } else if (cue.fullDoors >= 2) {
    const start = barW * 0.14;
    const end = barW * 0.84;
    for (let i = 0; i < cue.fullDoors; i++) {
      doorPositions.push(start + ((end - start) * i) / (cue.fullDoors - 1));
    }
  }

  // Overwing exit hatches sit centered around ~50% fuselage length
  const exitPositions: number[] = [];
  if (cue.overwingExits === 1) {
    exitPositions.push(barW * 0.5);
  } else if (cue.overwingExits === 2) {
    exitPositions.push(barW * 0.46, barW * 0.54);
  }

  return (
    <svg
      width={maxW + 10}
      height={24}
      viewBox={`0 0 ${maxW + 10} 24`}
      aria-label={`${cue.variant}: ${cue.lengthLabel}, ${cue.overwingExits} overwing exits, ${cue.fullDoors} cabin doors`}
      className="block shrink-0"
    >
      {/* Tailfin silhouette at right edge of fuselage */}
      <path
        d={`M ${barW - 11} ${y + 1} L ${barW - 2} 2 L ${barW + 2} 2 L ${barW - 1} ${y + 2} Z`}
        fill={fill}
        opacity={highlighted ? 0.85 : 0.7}
      />

      {/* Optional Boeing 747 upper-deck hump */}
      {cue.upperDeck && (
        <path
          d={
            cue.upperDeck === 'stretched'
              ? `M 8 ${y} C 11 4, 18 4, ${Math.round(barW * 0.44)} 5 L ${Math.round(barW * 0.48)} ${y} Z`
              : `M 8 ${y} C 11 4, 17 4, ${Math.round(barW * 0.28)} 5 L ${Math.round(barW * 0.32)} ${y} Z`
          }
          fill={fill}
        />
      )}

      {/* Fuselage body rounded pill */}
      <rect x={2} y={y} width={barW} height={h} rx={4.5} fill={fill} />

      {/* Subtle wing-root baseline underneath middle */}
      <line
        x1={Math.round(barW * 0.39)}
        y1={y + h + 2}
        x2={Math.round(barW * 0.61)}
        y2={y + h + 2}
        stroke={fill}
        strokeWidth={1.6}
        strokeLinecap="round"
        opacity={0.75}
      />

      {/* Full-size cabin door ticks */}
      {doorPositions.map((dx, i) => (
        <rect
          key={`d-${i}`}
          x={dx - 1}
          y={y + 1.5}
          width={2}
          height={h - 3}
          rx={0.5}
          fill={tickColor}
        />
      ))}

      {/* Overwing exit hatch ticks */}
      {exitPositions.map((ex, i) => (
        <rect
          key={`e-${i}`}
          x={ex - 1.4}
          y={y + 2}
          width={2.8}
          height={4.2}
          rx={0.6}
          fill="#fef08a"
          stroke={highlighted ? '#0a3963' : '#69737d'}
          strokeWidth={0.5}
        />
      ))}
    </svg>
  );
}
