import { useEffect, useRef, useState } from 'react';
import type { AttentionMap, CropBox } from '../../api/types';

interface PhotoFrameProps {
  imageUrl: string;
  alt: string;
  /** Exact normalized square the ViT actually inspected. */
  modelViewBox: CropBox | null;
  /** Optional ViT attention rollout grid (only shown when showFocusMap is true). */
  attentionMap: AttentionMap | null | undefined;
  showFocusMap: boolean;
  /** Dim outside the square only when answer is unsure/family/conflict or while dragging. */
  dimOutside: boolean;
  /** Optional OCR bounding box drawn once OCR is live. */
  ocrBbox: CropBox | null;
  ocrRegistration: string | null;
  /** Disable frame dragging while a request is in flight or viewing history. */
  interactive: boolean;
  onFrameCommit: (box: CropBox) => void;
}

type HandleKind = 'move' | 'nw' | 'ne' | 'sw' | 'se';
const MIN_SQUARE_PX = 64;
const CROP_EXPAND = 256 / 224; // Matches Resize(round(size*256/224)) + CenterCrop(size)

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

/**
 * Unified adjustable square frame directly on the hero photograph.
 *
 * Locked to a 1:1 pixel square so the rectangle never promises a wide aspect
 * ratio that the ViT's square center-crop cannot keep. On confident results,
 * renders only a thin outline (zero dimming) so the photograph stays clean;
 * gently dims the outer margin only while dragging or when the answer is unsure.
 */
export function PhotoFrame({
  imageUrl,
  alt,
  modelViewBox,
  attentionMap,
  showFocusMap,
  dimOutside,
  ocrBbox,
  ocrRegistration,
  interactive,
  onFrameCommit,
}: PhotoFrameProps) {
  const wrapperRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [draftBox, setDraftBox] = useState<CropBox | null>(null);
  const dragRef = useRef<{
    kind: HandleKind;
    startX: number;
    startY: number;
    origPx: { x: number; y: number; size: number };
    latest: CropBox;
    wrapW: number;
    wrapH: number;
  } | null>(null);

  const displayBox = draftBox ?? modelViewBox;
  const isDragging = draftBox !== null;
  const shouldDim = isDragging || dimOutside;

  // Draw optional general focus heatmap strictly inside the model's square box.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const W = 720;
    const H = 540;
    canvas.width = W;
    canvas.height = H;
    ctx.clearRect(0, 0, W, H);

    if (
      !showFocusMap ||
      draftBox !== null ||
      !modelViewBox ||
      !attentionMap ||
      attentionMap.values.length !== attentionMap.grid_size * attentionMap.grid_size
    ) {
      return;
    }

    const bx = Math.round(modelViewBox.x * W);
    const by = Math.round(modelViewBox.y * H);
    const bw = Math.max(1, Math.round(modelViewBox.width * W));
    const bh = Math.max(1, Math.round(modelViewBox.height * H));

    const g = attentionMap.grid_size;
    const offscreen = document.createElement('canvas');
    offscreen.width = g;
    offscreen.height = g;
    const octx = offscreen.getContext('2d');
    if (!octx) return;

    const imgData = octx.createImageData(g, g);
    const data = imgData.data;
    for (let i = 0; i < attentionMap.values.length; i++) {
      const v = clamp(attentionMap.values[i] / 100, 0, 1);
      const offset = i * 4;
      if (v < 0.1) {
        data[offset + 3] = 0;
      } else {
        data[offset] = Math.round(245 * (1 - v) + 220 * v);
        data[offset + 1] = Math.round(180 * (1 - v) + 46 * v);
        data[offset + 2] = Math.round(18 * (1 - v) + 22 * v);
        data[offset + 3] = Math.round(v * 155);
      }
    }
    octx.putImageData(imgData, 0, 0);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(offscreen, bx, by, bw, bh);
  }, [attentionMap, showFocusMap, modelViewBox, draftBox]);

  const startDrag = (kind: HandleKind) => (event: React.PointerEvent) => {
    if (!interactive || !wrapperRef.current || !displayBox) return;
    event.preventDefault();
    event.stopPropagation();
    const rect = wrapperRef.current.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;

    const target = event.currentTarget as HTMLElement;
    target.setPointerCapture(event.pointerId);

    const pxX = displayBox.x * rect.width;
    const pxY = displayBox.y * rect.height;
    const pxSize = Math.min(displayBox.width * rect.width, displayBox.height * rect.height);

    dragRef.current = {
      kind,
      startX: event.clientX,
      startY: event.clientY,
      origPx: { x: pxX, y: pxY, size: pxSize },
      latest: displayBox,
      wrapW: rect.width,
      wrapH: rect.height,
    };
    setDraftBox(displayBox);
  };

  const onPointerMove = (event: React.PointerEvent) => {
    const drag = dragRef.current;
    if (!drag) return;

    const dx = event.clientX - drag.startX;
    const dy = event.clientY - drag.startY;
    const { x: ox, y: oy, size: os } = drag.origPx;
    const { wrapW, wrapH } = drag;
    const maxAllowed = Math.min(wrapW, wrapH);
    const minPx = Math.min(MIN_SQUARE_PX, maxAllowed * 0.4);

    let nx = ox;
    let ny = oy;
    let ns = os;

    if (drag.kind === 'move') {
      nx = clamp(ox + dx, 0, wrapW - os);
      ny = clamp(oy + dy, 0, wrapH - os);
    } else if (drag.kind === 'se') {
      const delta = Math.abs(dx) >= Math.abs(dy) ? dx : dy;
      const limit = Math.min(wrapW - ox, wrapH - oy);
      ns = clamp(os + delta, minPx, limit);
    } else if (drag.kind === 'nw') {
      const right = ox + os;
      const bottom = oy + os;
      const delta = Math.abs(dx) >= Math.abs(dy) ? -dx : -dy;
      const limit = Math.min(right, bottom);
      ns = clamp(os + delta, minPx, limit);
      nx = right - ns;
      ny = bottom - ns;
    } else if (drag.kind === 'ne') {
      const bottom = oy + os;
      const delta = Math.abs(dx) >= Math.abs(dy) ? dx : -dy;
      const limit = Math.min(wrapW - ox, bottom);
      ns = clamp(os + delta, minPx, limit);
      ny = bottom - ns;
    } else if (drag.kind === 'sw') {
      const right = ox + os;
      const delta = Math.abs(dx) >= Math.abs(dy) ? -dx : dy;
      const limit = Math.min(right, wrapH - oy);
      ns = clamp(os + delta, minPx, limit);
      nx = right - ns;
    }

    const next: CropBox = {
      x: clamp(nx / wrapW, 0, 1),
      y: clamp(ny / wrapH, 0, 1),
      width: clamp(ns / wrapW, 0.05, 1),
      height: clamp(ns / wrapH, 0.05, 1),
    };
    drag.latest = next;
    setDraftBox(next);
  };

  const endDrag = () => {
    const drag = dragRef.current;
    if (!drag) return;
    dragRef.current = null;

    const origNorm = modelViewBox ?? drag.latest;
    const moved =
      Math.abs(drag.latest.x - origNorm.x) > 0.008 ||
      Math.abs(drag.latest.y - origNorm.y) > 0.008 ||
      Math.abs(drag.latest.width - origNorm.width) > 0.008 ||
      Math.abs(drag.latest.height - origNorm.height) > 0.008;

    // Pre-expand square by 256/224 around its center when margins allow so the
    // backend's Resize(439) + CenterCrop(384) lands directly on the user's square.
    const { wrapW, wrapH } = drag;
    const midX = (drag.latest.x + drag.latest.width / 2) * wrapW;
    const midY = (drag.latest.y + drag.latest.height / 2) * wrapH;
    const drawnPx = Math.min(drag.latest.width * wrapW, drag.latest.height * wrapH);
    const maxCenteredHalf = Math.min(midX, wrapW - midX, midY, wrapH - midY);
    const sendPx = Math.min(drawnPx * CROP_EXPAND, maxCenteredHalf * 2, Math.min(wrapW, wrapH));
    const finalPx = Math.max(drawnPx, sendPx);
    const sx = clamp(midX - finalPx / 2, 0, wrapW - finalPx);
    const sy = clamp(midY - finalPx / 2, 0, wrapH - finalPx);

    const committed: CropBox = {
      x: Number((sx / wrapW).toFixed(4)),
      y: Number((sy / wrapH).toFixed(4)),
      width: Number((finalPx / wrapW).toFixed(4)),
      height: Number((finalPx / wrapH).toFixed(4)),
    };
    setDraftBox(null);
    if (moved) {
      onFrameCommit(committed);
    }
  };

  const handles: Array<{ kind: HandleKind; pos: string; cursor: string; label: string }> = [
    { kind: 'nw', pos: '-left-1.5 -top-1.5', cursor: 'cursor-nwse-resize', label: 'Resize top-left' },
    { kind: 'ne', pos: '-right-1.5 -top-1.5', cursor: 'cursor-nesw-resize', label: 'Resize top-right' },
    { kind: 'sw', pos: '-left-1.5 -bottom-1.5', cursor: 'cursor-nesw-resize', label: 'Resize bottom-left' },
    { kind: 'se', pos: '-right-1.5 -bottom-1.5', cursor: 'cursor-nwse-resize', label: 'Resize bottom-right' },
  ];

  return (
    <div className="flex justify-center overflow-hidden rounded-xl border border-rule bg-[#14191f]">
      <div
        ref={wrapperRef}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        className="group relative inline-block max-w-full select-none touch-none"
      >
        <img
          src={imageUrl}
          alt={alt}
          draggable={false}
          className="block max-h-[500px] max-w-full w-auto h-auto"
        />

        {/* Optional general focus heatmap strictly inside the model square */}
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
        />

        {/* Locked 1:1 square frame showing where the model looked; dims only when unsure or dragging */}
        {displayBox && (
          <div
            role={interactive ? 'group' : undefined}
            aria-label="Square model inspection frame — drag or pull corners to reframe"
            onPointerDown={startDrag('move')}
            style={{
              left: `${displayBox.x * 100}%`,
              top: `${displayBox.y * 100}%`,
              width: `${displayBox.width * 100}%`,
              height: `${displayBox.height * 100}%`,
              boxShadow: shouldDim ? '0 0 0 9999px rgba(15, 23, 42, 0.28)' : 'none',
            }}
            className={`absolute transition-[box-shadow,border-color] ${
              shouldDim
                ? 'border-[1.5px] border-white/95'
                : 'border border-white/75 group-hover:border-white'
            } ${interactive ? 'cursor-move' : 'pointer-events-none'}`}
          >
            {interactive &&
              handles.map((h) => (
                <button
                  key={h.kind}
                  type="button"
                  aria-label={h.label}
                  onPointerDown={startDrag(h.kind)}
                  className={`absolute h-3 w-3 rounded-full border-2 border-white bg-accent shadow-sm transition-opacity ${
                    shouldDim ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus:opacity-100'
                  } ${h.pos} ${h.cursor}`}
                />
              ))}
          </div>
        )}

        {/* Draw OCR registration bounding box directly on the photo once OCR is live */}
        {ocrBbox && (
          <div
            aria-label={`Registration ${ocrRegistration ?? ''} region`}
            style={{
              left: `${ocrBbox.x * 100}%`,
              top: `${ocrBbox.y * 100}%`,
              width: `${ocrBbox.width * 100}%`,
              height: `${ocrBbox.height * 100}%`,
            }}
            className="pointer-events-none absolute border-2 border-emerald-400 bg-emerald-400/10"
          >
            {ocrRegistration && (
              <span className="absolute -top-6 left-0 rounded bg-emerald-700 px-1.5 py-0.5 font-mono text-xs font-medium text-white">
                {ocrRegistration}
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
