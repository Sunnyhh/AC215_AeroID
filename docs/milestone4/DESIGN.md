# AeroID — Application Design Document (Milestone 4)

> **Course:** Harvard AC 215 — Production AI Systems (Fall 2026)  
> **Team #100:** Allen Xu, Jeff Dai, Saurabh Saugar, Sunny Li  
> **Deliverable:** Milestone 4, Deliverable 1 — Application Design Document  
> **Rendered PDF:** [`AeroID_Application_Design_Document.pdf`](AeroID_Application_Design_Document.pdf)  
> **Related Docs:** [Root README](../../README.md) · [Backend API README](../../src/app/README.md) · [Frontend README](../../src/frontend/README.md) · [MS2 Wireframe](../app_wireframe.md)

---

## 1. Overview & Design Goals

AeroID identifies commercial and general-aviation aircraft variants (such as *Boeing 737-800* vs. *737-900* or *Airbus A318* vs. *A320*) from photographs.

Milestone 4 delivers a locally runnable, containerized full-stack application (`src/frontend` + `src/app`) built around our Milestone 3 Vision Transformer (`vit-s16-384-box-strong-e30`, 70.9% validation mean per-class accuracy over 100 FGVC-Aircraft variants), while settling the backend contracts and pipeline interfaces so upcoming stages (**Tail-Number OCR**, **Airframe Registry Lookup**, **Learned Router**, and **LLM Evidence Synthesis**) can be merged cleanly:

1. **One audience for the default interface:** The main `/` screen is built for a person with a photo—not a developer. Model run names, latencies, raw softmax decimals, unconfigured stage statuses, and JSON payloads live in a toggleable **Details** drawer (designed for the TF review and debugging) rather than cluttering the product view.
2. **Evidence-shaped answers keyed off `final`:** Rather than printing a single top-1 label regardless of certainty, `FinalResult` carries structured identity fields (`aircraft_type`, `variant`, `family`, `manufacturer`, `decided_by`, `answer_kind`) and chooses between three honest output shapes:
   - **Confident variant** (`variant`): specific model when confidence clears threshold or is verified by registry/LLM.
   - **Confident family, unsure variant** (`family`): e.g., *"Airbus A320 family — closest visual match is A318; could also be A319 or A320"*, turning narrow fuselage-length uncertainty into an accurate, useful answer.
   - **Uncertain** (`uncertain`): *"Not sure what aircraft this is"*, explaining that the image may not show an aircraft, the plane may be small in the frame, or it may be a post-2013 type (such as Boeing 787 or Airbus A350) outside the 100-class FGVC model.
3. **Zero-friction merge architecture for OCR, Registry, Router & LLM:**
   - Pipeline singleton built once in FastAPI `lifespan` (`get_pipeline()`) instead of per request.
   - Inference dispatched off the asyncio event loop via `asyncio.to_thread` so CPU PyTorch never stalls `/health`.
   - `VisionStage` and `OcrStage` execute concurrently via `ThreadPoolExecutor` once OCR is configured.
   - Every stage receives one shared `PipelineContext` holding untouched original image bytes (for OCR) plus optional normalized crop coordinates (cropped server-side only for ViT).
   - Outcome (`status`: `ok | no_match | skipped | not_configured | stub | error`) is cleanly separated from mechanism (`final.method`, `final.decided_by`).

---

## 2. User Interface Evolution, Wireframes & User Flows

### 2.1 Evolution Across Milestones (MS1 → MS4)

- **Milestone 1 (Proposal):** Defined the core concept of combining visual classification with tail-number OCR, airframe registry lookup, and evidence synthesis to disambiguate visually similar variants.
- **Milestone 2 (Skeleton):** Implemented the ASCII wireframe in [`docs/app_wireframe.md`](../app_wireframe.md) and a single static HTML page served by FastAPI returning stub JSON ([`docs/milestone2/app_screenshot.png`](../milestone2/app_screenshot.png)).
- **Milestone 3 (Cloud Run):** Connected the trained ViT-S/16 (`384 px`) to `/predict` ([`docs/milestone3/web_ui_707.png`](../milestone3/web_ui_707.png)), surfacing real-world UX issues: unconnected OCR/Registry displayed misleading `"Not readable"` / `"Not found"` cards, and closed-set OOD images (e.g., a car in [`docs/milestone3/web_ui_car.png`](../milestone3/web_ui_car.png)) produced `"Cessna Cessna 525 (8%)"` with a duplicate manufacturer prefix and no uncertainty handling.
- **Milestone 4 (Full-Stack Application):** Separated `src/frontend/` into its own React/Nginx container (`:3000`) with a balanced photo-first layout, self-hosted **IBM Plex Sans & IBM Plex Mono** on a warm archival-paper (`#F6F5F1`) and aviation-navy (`#0F4C81`) visual system, auto-run on upload/sample click, a **3-outcome CC0 sample tour** (*Exact match*, *Family only*, *Outside the model*), a single locked **1:1 square** adjustable frame on the photo (thin outline with zero dimming on confident answers; light dimming only while dragging or when unsure; optional `Focus map` checkbox), a deduplicated Seek-inspired `Manufacturer / Family / Variant` depth meter marking each step's source (`photo`, `demo data`, or `both`), to-scale fuselage-length SVG bars with door & overwing exit ticks placed beneath the photo on family answers, one unified tap-to-confirm candidate list (`Confirm` + `None of these` combobox), an optional **"Know the registration?"** field backed by **explicitly disclosed demo data** (`sample_registry.json`, 7 sample airframes, `/health.stages.registry = "stub"`) that demonstrates corroboration, out-of-model override, and **explicit conflict detection** (`Photo and registration disagree`), dedicated **Aircraft Profile** drawers, a toggleable `Details` drawer, 197-class `Supported aircraft` catalog, local versioned History, and the migrated `/contribute` portal.

### 2.2 Live Milestone 4 Screenshots

Captured from `http://localhost:3000` backed by the live MS3 ViT (`vit-s16-384-box-strong-e30`) via `docker compose up --build`:

| View | Capture |
|---|---|
| Identify Landing / 3-Outcome Sample Tour (`/`) | ![Identify Empty](screenshots/ms4_identify_empty.png) |
| Outcome 1 — **Exact match** (`Airbus A380`, 95%, clean undimmed photo, deduplicated `Airbus / A380`) | ![Identify Exact](screenshots/ms4_identify_exact.png) |
| Outcome 2 — **Family only** (`Airbus A320 family`, square frame + to-scale bars below photo + single `Confirm` list + above-the-fold registration box) | ![Identify Live](screenshots/ms4_identify_live.png) |
| Outcome 3 — **Outside the model** (Post-2013 Boeing 787-8 abstaining honestly) | ![Identify Uncertain](screenshots/ms4_identify_uncertain.png) |
| **Demo Registry Override** (Entering `PH-TFK` → `Demo data` badge, `Matched from demo data`, `Confirm Boeing 787-8`, `Not in the 100-class model`) | ![Registry Override](screenshots/ms4_registry_override.png) |
| **Conflict Reconciliation** (Entering `G-EUPT` / Airbus A319 on the Boeing 787 photo → explicit `Photo and registration disagree` state) | ![Conflict State](screenshots/ms4_conflict.png) |
| **Aircraft Profile Drawer** (`About the Airbus A320 family →`, scaled variants & catalog links) | ![Aircraft Type Drawer](screenshots/ms4_type_drawer.png) |
| Toggleable Technical **Details** Drawer (kept frame %, 12-layer CLS rollout, 5 stages, raw softmax, JSON) | ![Details Drawer](screenshots/ms4_details_drawer.png) |
| **Supported aircraft** Catalog Drawer (`100` recognized vs. `97` collecting) | ![Catalog Drawer](screenshots/ms4_catalog_drawer.png) |
| Migrated **Contribute** Portal (`/contribute`) | ![Contribute Portal](screenshots/ms4_contribute.png) |

### 2.3 Primary & Secondary User Flows

1. **Identify an aircraft (`/`):** Drop, browse, paste (`Cmd/Ctrl+V`), or pick one of the three outcome samples → identification runs automatically (`POST /api/predict`) → the photo stays hero on the left with a locked 1:1 square frame showing where the model looked (undimmed thin outline on confident matches; light dim while dragging or unsure; optional `Focus map` checkbox) and, on family answers, a to-scale fuselage-length comparison directly below the photo. The right column presents the headline, deduplicated `Manufacturer / Family / Variant` depth meter with explicit source attribution, an above-the-fold **"Know the registration?"** field (backed by 7 clearly labelled demo airframes in Milestone 4, demonstrating corroboration, out-of-model lookup, and conflict detection before live OpenSky/FAA lookup lands in Milestone 5), and a single `Visual matches` list with 1-click `Confirm` or `None of these` search (`POST /api/feedback`).
2. **Contribute labelled photos (`/contribute`):** Team member enters shared passcode → selects name → drops batch of up to 30 MB originals → enters tail registration (auto-normalized via `GET /api/contribute/registration`) and aircraft variant (searchable combobox with ICAO aliases & Boeing/Airbus subcode stripping) → uploads untouched originals to `aeroid_2026`.

---

## 3. Solution Architecture

```mermaid
flowchart LR
    Browser["User Browser (Desktop / Showcase QR Phone)"]

    subgraph AppStack["Online App Stack (docker compose up --build)"]
        FE["src/frontend (Nginx 1.27 + React 19 :3000)"]
        API["src/app (FastAPI + Uvicorn :8000)"]
        FE -- "Reverse proxy /api/*" --> API
    end

    subgraph Pipeline["Singleton AeroIdPipeline (src/app/pipeline)"]
        VIT["VisionStage (ViT-S/16 384 - Active)"]
        OCR["OcrStage (Parallel w/ ViT - Planned)"]
        REG["RegistryStage (Skipped if no reg - Planned)"]
        RTR["RouterStage (Accept vs Escalate - Planned)"]
        SYN["SynthesisStage (Deterministic / LLM - Active)"]
        VIT --> REG
        OCR --> REG
        REG --> RTR --> SYN
    end

    subgraph External["Planned External Data & LLM Services"]
        REGDB["Airframe Registry (OpenSky Global + FAA US Cache)"]
        LLM["LLM API (Gemini / OpenAI, Rate-Limited + Cached)"]
    end

    subgraph Offline["Offline ML & Data (profiles: pipeline / Vertex AI)"]
        DP["src/data_pipeline"]
        MD["src/model + Vertex AI + W&B"]
        STORE["Storage (./data or gs://ac215-aeroid-data)"]
        DP --> STORE
        STORE --> MD
        MD --> STORE
    end

    Browser -- "HTTP :3000" --> FE
    API --> Pipeline
    REG -. "Lookup" .-> REGDB
    SYN -. "On router escalate" .-> LLM
    STORE -. "Weights at startup" .-> API
    API -. "Contribute & Feedback writes" .-> STORE
```

### Container Packaging Tradeoff (MS4 → MS5 Kubernetes)

Currently `src/app` packages FastAPI + CPU PyTorch in one container (~1.5 GB). Adding a heavy OCR runtime (e.g., PaddleOCR / EasyOCR + OpenCV system libraries) will roughly double image size and memory footprint. For Milestone 5 Kubernetes deployment, we will decide between:
- **Separate `ocr` microservice** (preferred if OCR requires distinct native libs or independent scaling from ViT), called over internal K8s ClusterIP inside `OcrStage.run(ctx)`, or
- **Same container / hosted Vision OCR API** if latency and memory fit within a single pod budget.

Because `OcrStage` sits behind a clean Python `Protocol`, switching between in-process and remote HTTP OCR requires changing only that adapter.

---

## 4. Technical Architecture

| Layer | Technologies | Notes & Design Choices |
|---|---|---|
| **Frontend** | React 19, TypeScript 5.8 (strict), Vite 6, Tailwind CSS v4 | Self-hosted `@fontsource/ibm-plex-sans` & `ibm-plex-mono` (zero CDN dependency for booth Wi-Fi); archival paper (`#F6F5F1`) & aviation navy (`#0F4C81`); body ≥ 15 px; canvas attention rollout overlay; 16-family spotter guide; Escape/focus-managed drawers; versioned `aeroid_history_v2` checking `schema_version === 2`. |
| **Web Proxy** | `node:22-alpine` → `nginx:1.27-alpine` (`:3000`) | SPA fallback (`try_files`) for `/contribute`, `/api/*` proxy → `http://app:8000/*`, `client_max_body_size 35m` for 30 MB camera originals. |
| **Backend API** | Python 3.11, FastAPI, Uvicorn, Pydantic v2 (`:8000`) | Pipeline singleton built once in `lifespan`; inference executed via `asyncio.to_thread` so CPU PyTorch never blocks `/health`; backend `taxonomy.resolve_aircraft_type()` handles Boeing/Airbus subcodes (`A320-214 → A320`, `737-8AS → 737-800`). |
| **Inference & Feedback** | PyTorch CPU + `timm` (`ViT-S/16 384`), JSONL feedback store | Server-side crop applied only to ViT input while preserving original bytes for OCR; `POST /feedback` records user verdicts linked by `request_id`. |
| **Registry & LLM (Planned)** | OpenSky + FAA N-number registry cache; LLM API via router | International tail prefixes (`PH-`, `F-`, `G-`) require global coverage (OpenSky / ADS-B Exchange) alongside FAA US data; public LLM endpoints require SHA-256 image-hash caching and per-IP rate limiting before showcase launch. |

---

## 5. End-to-End Data Flow

```mermaid
flowchart TD
    RAW["FGVC-Aircraft Archive (2.75 GB)"] --> ING["Ingest & MD5 Check (INGEST.json)"]
    ING --> PRE["Preprocess (20px Banner Crop, 320px, Manifest + Version Hash)"]
    PRE --> TRN["Vertex AI Training (ViT-S/16 384px, BoxCrop +10%, W&B)"]
    TRN --> ART["Versioned Artifacts: best.pt, args.json, classes.json"]
    ART --> LOAD["FastAPI Lifespan: Build Singleton Pipeline"]

    USR["User Photo (Original Bytes) + Optional Normalized Crop Coords"] --> FE["React Frontend (:3000)"]
    FE -- "POST /api/predict" --> VAL["FastAPI Validation + asyncio.to_thread"]
    VAL --> VIT["VisionStage (Server Crop -> ViT Softmax -> Top-5 + Family Rollup)"]
    VAL --> OCR["OcrStage (Full Original Pixels, Parallel w/ ViT)"]
    VIT --> REG["RegistryStage (Skipped if no reg -> Taxonomy Subcode Map)"]
    OCR --> REG
    REG --> RTR["RouterStage (Auto-Accept vs LLM Escalate)"]
    RTR --> SYN["SynthesisStage -> Self-Contained FinalResult"]
    SYN -- "PredictResponse v2 + request_id" --> FE
    FE -- "Optional POST /api/feedback" --> FB["data/feedback/feedback.jsonl + JSON Logs"]

    SPOT["Team Contributor"] --> CUI["/contribute Portal"]
    CUI -- "POST /api/contribute" --> STORE["UploadStore (aeroid_2026/uploads/)"]
    STORE -- "make convert-2026" --> PRE
```

---

## 6. Runtime Sequence Diagrams

### 6.1 Primary Flow: Identify an Aircraft (`POST /api/predict`)

```mermaid
sequenceDiagram
    actor User
    participant SPA as React Frontend (:3000)
    participant API as FastAPI Backend (:8000)
    participant Pipe as AeroIdPipeline (ThreadPool)

    User->>SPA: Drop/paste photo or click sample (optional adjustable crop)
    SPA->>API: POST /api/predict (original file + optional crop_x/y/w/h)
    API->>API: Validate MIME, <=10 MB, parse CropBox
    API->>Pipe: asyncio.to_thread(pipeline.run, ctx)
    par Vision & OCR
        Pipe->>Pipe: VisionStage: server crop -> ViT-S/16 softmax -> Top-5 & family rollup
    and
        Pipe->>Pipe: OcrStage: full original pixels (not_configured -> skipped overhead)
    end
    Pipe->>Pipe: RegistryStage (skipped if no reg) -> RouterStage -> SynthesisStage
    Pipe-->>API: PredictResponse v2 (schema_version=2, request_id, final)
    API->>API: Log structured JSON line to stdout
    API-->>SPA: 200 OK JSON
    SPA-->>User: Render photo (+ OCR box if present), final headline, visual matches & feedback
```

### 6.2 Secondary Flow: Contribute Labelled Photo (`POST /api/contribute`)

```mermaid
sequenceDiagram
    actor Spotter
    participant SPA as Contribute View (/contribute)
    participant API as FastAPI (/api/contribute/*)
    participant Store as UploadStore (./data or GCS)

    Spotter->>SPA: Enter passcode -> pick contributor name
    SPA->>API: GET /contribute/names & /contribute/registrations
    API-->>SPA: Contributor list + known tail-to-variant map
    Spotter->>SPA: Drop originals, type tail registration & select variant
    SPA->>API: GET /contribute/registration?value=g+eupt
    API-->>SPA: {"registration": "G-EUPT", "recognised": true}
    Spotter->>SPA: Click Upload
    SPA->>API: POST /contribute (multipart + passcode/name headers)
    API->>Store: Save original image + SHA-256 JSON label record
    API-->>SPA: 200 OK {"image_id", "duplicate", "warnings"}
```

---

## 7. API Contract Summary

OpenAPI schema is served live at `http://localhost:8000/docs` (`/openapi.json` can be exported to generate or validate TypeScript types in CI).

| Method | Path | Auth | Request / Key Response Fields | Errors |
|---|---|---|---|---|
| `GET` | `/` | Public | Service metadata (`service`, `version`, `docs`, `health`, `catalog`) | — |
| `GET` | `/health` | Public | `model`, `is_stub`, `img_size`, `num_classes`, thresholds, `stages.{vit,ocr,registry,router,synthesis}` | — |
| `GET` | `/catalog` | Public | `total_classes` (197), `supported_count` (100), `upcoming_count` (97), `manufacturers[]`, `classes[]` | — |
| `POST` | `/predict` | Public | `file` (JPEG/PNG/WebP ≤10 MB), optional `crop_x/y/w/h`, `?top_k=5` → `PredictResponse` v2 (`schema_version`, `request_id`, `crop_applied`, `vit`, `ocr`, `registry`, `router`, `final`) | `400`, `413`, `415`, `422` |
| `POST` | `/feedback` | Public | JSON `{request_id, verdict, predicted_type, correct_variant, note}` → `{"status": "recorded"}` | `422` |
| `GET` | `/contribute/config` | Public | `max_upload_mb` (30), `other`, `classes[]` | — |
| `GET` | `/contribute/registration` | Public | `?value=` → normalized registration & `recognised` flag | `422` |
| `GET` | `/contribute/names`, `/registrations` | Passcode | `X-Contribute-Passcode` header | `401` |
| `POST` | `/contribute` | Passcode + Name | Multipart original ≤30 MB + labels → `image_id`, `duplicate`, `warnings[]` | `400`, `401`, `403`, `409`, `413`, `415`, `422` |

---

## 8. Code Organization, Known Limitations & Roadmap

```text
AC215_AeroID/
├── docker-compose.yml       # Default: app (:8000) + frontend (:3000); ML under profiles: [pipeline]
├── .env.example             # Thresholds + optional GCS URIs + future OCR/Registry/LLM env slots
├── Makefile                 # make up, test-app, lint-app, check-frontend, test-pipeline
├── docs/milestone4/         # DESIGN.md, AeroID_Application_Design_Document.pdf, live screenshots
├── src/
│   ├── frontend/            # React 19 + Vite + TS + Tailwind + Nginx (:3000)
│   ├── app/                 # FastAPI backend (:8000): api.py, model.py, feedback.py, pipeline/, tests/
│   ├── data_pipeline/       # Ingest, preprocess, convert-2026
│   └── model/               # ViT training & evaluation
└── vertex/                  # Vertex AI custom job YAML + KFP v2 pipeline
```

### Verified Local Checks (Ready for Objectives 3–4 GitHub Actions CI)

- **Backend (`src/app`):** `make test-app` (**81 passed** covering API v2, `model_view_box`, real ViT attention rollout, server crop, optional `user_registration` + `DemoRegistryStage` (`stub` / `is_demo`), explicit `conflict` reconciliation, 3 visual answer shapes, registry agreement/override, `skipped` status, fault isolation, feedback, contribute) and `make lint-app` (`ruff check`, 0 errors).
- **Frontend (`src/frontend`):** `make check-frontend` (`tsc --noEmit`, `eslint .`, `vitest run` **8 behavioral tests**, `vite build`, 0 errors).
- **Data / Vertex (`src/data_pipeline`, `vertex/`):** `make test-pipeline` (**48 passed**: 32 data-pipeline + 16 vertex tests; `ruff check`, 0 errors).
- **Compose (`docker compose up --build`):** Single-command startup verified with live ViT-S/16 (`384 px`) and zero-config Stub Mode fallback.

### Known Limitations & Open Engineering Items

1. **Center-crop length cutoff on side-on photos:** Our MS3 model (`eval_mode="crop"`, `Resize(439) + CenterCrop(384)`) trims the nose and tail on wide side-profile uploads, which is the primary cue separating fuselage-length variants (`A318/A319/A320/A321`, `737-700/800/900`). Next modeling iteration: evaluate and retrain with pad-to-square (letterbox) preprocessing and measure served-path accuracy on uncropped field photos.
2. **Probability calibration:** Current thresholds (`0.35 / 0.50 / 0.65`) operate on raw ViT softmax outputs. Before finalizing router escalation cutoffs, we will fit temperature scaling on the FGVC validation split.
3. **Privacy, EXIF & public abuse controls:** Identify uploads are processed in memory and discarded; contributed originals currently retain EXIF capture timestamps (GPS tags should be stripped before any public dataset export). Before exposing an LLM-backed `/predict` at the Dec 14 showcase, add per-IP rate limiting and SHA-256 image-hash response caching.
4. **TypeScript ↔ OpenAPI sync:** `src/frontend/src/api/types.ts` currently mirrors `pipeline/schemas.py` manually; CI in Objectives 3–4 should validate or generate `types.ts` directly from FastAPI's `/openapi.json`.
5. **Streaming progress for multi-stage latency:** Once OCR, network registry lookup, and LLM synthesis run sequentially/in parallel, `/predict` should add an SSE/NDJSON streaming mode (or staged progress endpoint) so users see ViT results in ~400 ms while slower tools complete.
