# aeroid-frontend

User-facing React application for AeroID, built with **React 19 + Vite + TypeScript + Tailwind CSS v4** and packaged in its own multi-stage Docker container served via **Nginx on port `3000`**.

## Interface Design

Built for a single primary user on the default view—someone uploading an aircraft photograph from a laptop or phone—while keeping full model telemetry accessible in a toggleable drawer for technical demos and debugging:

- **Photo-first layout & aviation identity:** The uploaded photograph takes ~60% of the viewport width; answers render in plain typography (body ≥ 15 px) on warm archival-paper surfaces (`#F6F5F1` canvas, `#FFFFFF` content, `#DFDDD3` hairline rules) with a single aviation-navy accent (`#0F4C81`). Green, amber, and red are reserved for evidence agreement/conflict and API errors.
- **Self-hosted IBM Plex typography (zero CDN):** Bundles Latin subsets of `@fontsource/ibm-plex-sans` and `@fontsource/ibm-plex-mono` directly into Nginx (`89 KB` JS + `6 KB` CSS gzipped) so the app has a cohesive editorial identity while loading reliably on offline or congested showcase Wi-Fi.
- **Locked 1:1 square frame on the photo:** One white square shows the exact region analyzed by the model (thin outline with zero dimming on confident matches; light dimming only while dragging or when unsure; optional `Focus map` checkbox). Dragging any corner keeps a square matching the ViT's square input and re-runs inference on release while keeping original pixels for OCR.
- **Identification patterns from leading recognition apps:**
  - **Deduplicated taxonomic depth meter (Seek):** Fills `Manufacturer / Family / Variant` (collapsing duplicates like `Airbus / A380`) and marks whether each step came from `photo`, `demo data`, or both.
  - **To-scale fuselage comparison under the photo (Merlin):** Draws proportional vector silhouettes with full cabin doors and overwing exit hatches beneath the hero photo on multi-variant family answers (cited to manufacturer Airport Planning Manuals), keeping the right column to one unified `Confirm` list.
  - **Dedicated aircraft profiles (Merlin / Seek):** Every result and catalog entry links to an **Aircraft Profile** sheet (`About the … →`).
  - **Optional registration prior & conflict reconciliation (iNaturalist / Flightradar24):** Above-the-fold **Know the registration?** field queries 7 explicitly labelled **demo airframe records** (`Demo data`, `/health.stages.registry = "stub"`), demonstrating corroboration, out-of-model override (`Confirm Boeing 787-8`), and explicit **conflict detection** (`Photo and registration disagree`) when a typed registration contradicts the photograph.

## Screens & Features

| Surface | Route / Trigger | Capabilities |
|---|---|---|
| **Identify** | `/` | Drag-and-drop / click / clipboard-paste upload (auto-runs immediately; phone-friendly HEIC & >10 MB messaging), 3 CC0 Wikimedia Commons sample photos (zero FGVC images), adjustable **Crop to aircraft** box (movable + 4-corner-resizable, sends untouched original image + normalized `crop_x/y/w/h` coords so future OCR retains full resolution), `final`-driven answer panel, inline *Was this right?* feedback (`POST /api/feedback`), and full-width API-offline banner visible on mobile. |
| **Play** | `/play` | "Beat the model": five CC0 photos, four choices each, scored against AeroID's recorded answers (`src/data/playRounds.json`). Refresh them with `play-photos/record.py` after deploying a new model. `play-photos/sample_dataset.py` swaps in random dataset photos on this machine only. |
| **Ask** | `/ask` | Chat with the app's Gemini model about telling aircraft apart, or about the latest identification. Needs `AEROID_LLM_PROVIDER=gemini` on the backend; otherwise the page says it is off. |
| **Gallery** | `/gallery` | Photos whose contributor ticked "Show in the public Gallery" on `/contribute`, with search by type or registration. Uploading the photo again without the tick removes it. |
| **Technical Details** | Top bar `Details` | Toggleable drawer for TF presentations and debugging: active model run, resolution, `request_id`, all 5 pipeline stages with status & latency, raw ViT softmax decimals, formatted JSON payload, and link to `/api/docs`. |
| **Contribute** | `/contribute` | Full React migration of the `aeroid_2026` labelled photo uploader: shared passcode + contributor selector auth (`Remember me`), multi-photo batch queue (≤30 MB originals), searchable aircraft taxonomy combobox with alias & engine-code matching (`A330-343 → A330-300`, `737-8AS → 737-800`), live registration normalization & known-registration auto-fill, `Copy from row above`, duplicate/mismatch warnings. |
| **Supported Aircraft** | Top bar `Supported aircraft` | Live `GET /api/catalog` drawer indexing all 197 taxonomy types—separating the 100 recognized by the current ViT from 97 newer/finer types collecting photos for `aeroid_2026` (787, A350, A220, etc.)—with direct links to Contribute. |
| **Session History** | Top bar `History` | Local browser ring buffer (`aeroid_history_v2`, schema-versioned) storing the last 12 identifications with thumbnails for quick comparison. All drawers support `Escape`-to-close, body scroll lock, and focus restoration. |

## Running Locally

### Option 1: Full Stack via Docker Compose (Recommended — Single Command)

From the repository root:

```bash
docker compose up --build
```

- **Frontend:** http://localhost:3000
- **Backend API:** http://localhost:8000 (Swagger UI at http://localhost:8000/docs)

Nginx serves the SPA and reverse-proxies `/api/*` → `http://app:8000/*` with a 35 MB body limit so 30 MB original Contribute uploads work seamlessly without browser CORS complexity.

### Option 2: Native Vite Dev Server (Hot Reload)

Start the FastAPI backend on `:8000` (`cd src/app && uv run aeroid-app`), then:

```bash
cd src/frontend
npm install
npm run dev
# Opens on http://localhost:3000 with /api proxied to http://localhost:8000
```

## Quality & CI Scripts

Designed to drop directly into GitHub Actions (Milestone 4 Objectives 3–4):

```bash
cd src/frontend
npm run typecheck   # tsc --noEmit (strict TypeScript)
npm run lint        # ESLint 9 + react-hooks rules
npm test            # Vitest + React Testing Library (29 tests)
npm run build       # Production bundle verification
```
