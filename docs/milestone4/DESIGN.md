# AeroID: Application Design Document (Milestone 4)

> **Course:** Harvard AC 215, Fall 2026
> **Team #100:** Allen Xu, Jeff Dai, Saurabh Saugar, Sunny Li
> **PDF version:** [`AeroID_Application_Design_Document.pdf`](AeroID_Application_Design_Document.pdf)
> **Related:** [Root README](../../README.md) · [Backend README](../../src/app/README.md) · [Frontend README](../../src/frontend/README.md)

## 1. Overview

AeroID names the exact aircraft variant in a photo: a *Boeing 737-800*, not just "a Boeing". Variants of one family often differ only in length, so a photo alone is not always enough. AeroID therefore combines four sources of evidence:

1. **Vision:** a fine-tuned Vision Transformer (ViT) compares the photo with 100 aircraft variants.
2. **OCR:** the registration painted on the aircraft is read from the photo.
3. **Registry:** the registration is looked up to find the type that airframe is registered as.
4. **Verdict:** a language model (LLM) weighs the evidence and gives the answer with a one-sentence reason. If the LLM is off or fails, fixed rules decide instead.

The application starts with one command, `docker compose up --build`. The website is then at `http://localhost:3000` and the API at `http://localhost:8000`.

## 2. User Interface

### 2.1 From wireframe to application

The Milestone 2 wireframe ([`docs/app_wireframe.md`](../app_wireframe.md)) set the flow the app still follows: upload a photo, see one final answer, then see the evidence behind it.

```text
+--------------------------------------------------+
|  FINAL ANSWER:  Boeing 737-800                   |
|  ViT prediction and registry lookup agree.       |
|                                                  |
|  +-------------+ +-------------+ +-------------+ |
|  | Vision (ViT)| | OCR         | | Registry    | |
|  | 737-800 87% | | N12345      | | 737-800 ✓   | |
|  +-------------+ +-------------+ +-------------+ |
+--------------------------------------------------+
```

| Milestone | Interface | What changed |
|---|---|---|
| 2 | ![Milestone 2 page](../milestone2/app_screenshot.png) | One static page with sample answers |
| 3 | ![Milestone 3 page](../milestone3/web_ui_707.png) | The trained ViT answers, deployed on Cloud Run |
| 4 | ![Milestone 4 landing page](screenshots/identify_landing.png) | A separate React application; OCR, registry and LLM all live |

### 2.2 Main user flow: identify an aircraft

1. The user drops, chooses, pastes or takes a photo. Identification starts by itself.
2. Evidence cards fill in one by one as each step finishes, so the wait is never blank.
3. The answer appears with its reason and the source of each part (photo or registry).
4. The user can confirm the answer or pick the right aircraft, which is saved as feedback.
5. A confident answer unlocks that aircraft's trading card in the Hangar.

**The registry corrects the photo model.** The ViT's first guess is an A330-200. The registration PH-TFA is read and looked up, and the final answer is the correct 737-800.

![Identification decided by the registry](screenshots/identify_registry.png)

**No readable registration.** The answer comes from the photo, and a new card is unlocked.

![Identification from the photo alone](screenshots/identify_photo.png)

### 2.3 Second user flow: beat the model

1. The user sees a photo and four possible aircraft, and picks one.
2. The page shows the right answer, and how AeroID did: its guess from the photo alone, the registration it read, and its final answer.
3. After five photos, the page shows the final score for both sides.

![A question in the Play game](screenshots/play_question.png)

![The answer, with AeroID's evidence](screenshots/play_reveal.png)

The photos are fixed, so AeroID's answers were recorded once from the live application (`src/frontend/play-photos/record.py`). The game is instant, works without model weights, and makes no LLM calls. The 14 published photos are CC0 from Wikimedia Commons. For a demonstration on our own machine, the game can instead use a random sample of the dataset's test photos (`sample_dataset.py`). Those are licensed for research only, so they are kept out of git and out of every deployment.

### 2.4 Other pages

| Page | Purpose |
|---|---|
| **Hangar** (`/hangar`) | The user's collection of 17 aircraft trading cards, kept in the browser |
| **Contribute** (`/contribute`) | The team uploads labelled photos for the next training dataset; needs a passcode |
| **Supported aircraft** | Searchable list of 197 types: 100 the model knows and 97 being collected |
| **History** | The last identifications on this device |
| **Details** | Model name, time per step and raw scores, for debugging and review |
| **Gallery** (`/gallery`) | The team's own photos, labelled by type and registration. A photo appears only if its contributor ticks a box; the public copy has no camera or location data |
| **Ask** (`/ask`) | A chat about telling aircraft apart, and about why AeroID gave its latest answer. It uses the same Gemini model |

![Ask AeroID explaining an identification](screenshots/ask.png)

![Hangar](screenshots/hangar.png)

![Technical details](screenshots/details_drawer.png)

## 3. Solution Architecture

```mermaid
flowchart TB
    U["User's browser"] --> FE["Frontend container<br/>React + Nginx, port 3000"]
    FE -- "/api/*" --> API["Backend container<br/>FastAPI, port 8000"]
    subgraph P["Identification pipeline (inside the backend)"]
        V["Vision: ViT"]
        O["OCR: RapidOCR"]
        R["Registry: OpenSky snapshot"]
        S["Verdict: LLM or rules"]
        V --> R
        O --> R
        R --> S
    end
    API --> P
    S -. "Cloud Run only" .-> G["Gemini on Vertex AI"]
    subgraph T["Offline: data and training"]
        D["Data pipeline"] --> M["Training on Vertex AI"]
    end
    M -- "model weights" --> V
    API -- "contributed photos" --> D
```

The same code runs in two ways:

| | Local (Docker Compose) | Cloud Run |
|---|---|---|
| Containers | Two: `frontend` and `app` | One: the backend also serves the built pages |
| Model weights | From `data/runs/`, or sample answers if there are none | From Cloud Storage |
| OCR and registry | On when model weights are present | On |
| Final answer | Rules | LLM, with rules as the fallback |

## 4. Technical Architecture

| Layer | Technology | Why |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4 | Typed components; fonts are bundled, so it works on any network |
| Web server | Nginx 1.27 | Serves the pages and forwards `/api/*`, so the browser talks to one address |
| Backend | Python 3.11, FastAPI, Pydantic | Checked requests and responses, with automatic API documentation |
| Vision | PyTorch, timm, ViT-S/16 at 384 px | 70.9% mean per-class accuracy on the validation set |
| OCR | RapidOCR on ONNX Runtime | Runs on a CPU, no key or cost; read 80.7% of 150 legible registrations exactly |
| Registry | Snapshot of the OpenSky aircraft database | Covers registrations worldwide, with no network call |
| LLM | Gemini (`gemini-3.5-flash-lite`) on Vertex AI | Sees the photo and all the evidence; limited to 500 calls a day per instance |
| Training | Vertex AI, Weights & Biases | Repeatable runs on versioned data |

**Design patterns**

- **Replaceable steps.** Each pipeline step follows a small Python interface (`Protocol`), so one can be changed without touching the others. A router step is defined but not in use.
- **Safe failure.** If OCR, the registry or the LLM fails, the pipeline continues with the evidence it has.
- **One model in memory.** The pipeline is built once at startup. Predictions run in a worker thread, so the server keeps responding.
- **Progress as it happens.** `/predict/stream` sends each step's result as soon as it is ready.

## 5. Data Flow

```mermaid
flowchart TD
    A["FGVC-Aircraft archive"] --> B["Ingest: check the MD5"]
    B --> C["Preprocess: crop banner, resize,<br/>write manifest and dataset version"]
    C --> D["Train the ViT on Vertex AI"]
    D --> E["Saved model: weights, classes, settings"]
    E --> F["Backend loads the model at startup"]
    P["User's photo"] --> W["Frontend"]
    W -- "POST /api/predict/stream" --> F
    F --> V["ViT guesses"]
    F --> O["OCR reads the registration"]
    V --> R["Registry lookup"]
    O --> R
    R --> L["LLM or rules choose the answer"]
    L --> W
    W -- "POST /api/feedback" --> FB["Saved feedback"]
```

## 6. Sequence Diagram: Identify an Aircraft

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend
    participant API as FastAPI
    participant Pipe as Pipeline
    participant LLM as Gemini
    User->>FE: Choose a photo
    FE->>API: POST /api/predict/stream
    API->>API: Check file type and size
    API->>Pipe: Run in a worker thread
    par At the same time
        Pipe->>Pipe: ViT guesses the variant
    and
        Pipe->>Pipe: OCR reads the registration
    end
    Pipe-->>FE: Vision and OCR results, as each is ready
    Pipe->>Pipe: Look up the registration
    Pipe-->>FE: Registry result
    Pipe->>LLM: Photo and evidence
    LLM-->>Pipe: Type, confidence and reason
    Note over Pipe,LLM: Rules decide if the LLM is off or fails
    Pipe-->>FE: Final answer
    FE-->>User: Answer, evidence and trading card
```

## 7. API Contract

Interactive documentation is at `http://localhost:8000/docs`. Through the website, every path starts with `/api`.

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/health` | | Model name, status of each step, confidence thresholds |
| GET | `/catalog` | | All 197 aircraft types, and whether the model knows each |
| POST | `/predict` | `file` (JPEG, PNG or WebP, up to 10 MB); optional crop and registration | `vit`, `ocr`, `registry`, `router`, `final` |
| POST | `/predict/stream` | `file` | One JSON line per step, then the same response as `/predict` |
| POST | `/ask` | `messages`, optional `evidence` (JSON) | `answer`; 503 when the LLM is off, 429 after the daily limit |
| GET | `/gallery`, `/gallery/photos/{image_id}` | | Photos chosen for the Gallery, newest first |
| GET | `/play/rounds`, `/play/photos/{name}` | | Dataset photos for the game; empty unless this machine has them |
| POST | `/feedback` | Request ID, `correct` or `wrong`, and optionally the right variant | `recorded` |
| GET | `/contribute/config` | | Upload limit and aircraft types |
| GET | `/contribute/registration` | `value` | The registration in standard form |
| GET | `/contribute/names`, `/contribute/registrations` | Passcode | Contributors; known registrations |
| POST | `/contribute` | Passcode, name, photo (up to 30 MB) and labels | Image ID and any warnings |

Rejected uploads return a clear message with status 400 (unreadable), 413 (too large), 415 (wrong file type) or 422 (invalid fields).

## 8. Code Organization

```text
src/frontend/        React application (container 1)
  src/components/    one folder per page: identify, hangar, play, gallery...
  src/api/           the only code that calls the backend
  src/data/          trading cards, game rounds, family guides
src/app/             FastAPI backend (container 2)
  api.py             routes
  pipeline/          the identification steps and their order
  model.py, ocr.py, registration_types.py, llm.py    one file per tool
  tests/             backend tests
src/data_pipeline/   ingest and preprocess the dataset
src/model/           training and evaluation
vertex/              Vertex AI training job and pipeline
.github/workflows/   continuous integration
```

### Tests

| Part | Tests | Run in CI |
|---|---|---|
| Backend | 171 (93% coverage) | Yes |
| Frontend | 29 | Yes |
| Whole application in Docker | Upload a photo through the website | Yes |
| Data pipeline and Vertex pipeline | 48 | Not yet; run with `make test-pipeline` |

## 9. Known Limitations

1. **The photo model does much worse on photos from outside its dataset.** On a random 300 validation photos, the deployed code scores 67% on full photos and 65% on photos cropped to the aircraft, close to the official 70.9%. On 40 random test photos, the ViT alone named 26 and the full pipeline 30. On the 14 photos in the Play game, from Wikimedia Commons, the ViT alone named 2 correctly and the full pipeline named 10 (extended-range and freighter versions counted as the same type). Shrinking those photos to the training resolution and cropping them by hand raised the ViT to 6 of 14. That is a small sample, so it is a lead, not a conclusion.
2. **LLM answers can vary.** The same photo can get a different variant on a second try, mostly when no registration can be read.
3. **A misread registration can mislead.** In one Play photo, PH-AOI was read as PH-AQI, which belongs to a different aircraft.
4. **Confidence thresholds are not calibrated.** They were chosen by hand on the raw ViT scores.
5. **No limit per visitor.** The daily LLM cap protects the cost, but one visitor could use it up.

## 10. Next: Milestone 5

- Measure the photo model on the team's own photos, then test automatic cropping at the training resolution and retrain with more varied photos.
- Add the data and Vertex pipeline tests to CI, and deploy automatically when code is merged.
