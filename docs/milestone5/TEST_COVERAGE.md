# Test coverage and untested code (Milestone 5)

Measured on 2026-12-08 on branch `feature/ms5-ci`.

## Summary

| Package | Tests | Coverage | In CI |
|---|---|---|---|
| Backend API `src/app` (`aeroid_app`) | 171 | **93%** (gate: 70%) | Yes |
| Frontend `src/frontend` | Vitest suite | not measured | Yes |
| Data pipeline `src/data_pipeline` | 32 | see below | Yes |
| Vertex pipeline `vertex` | 31 | 98% (`pipeline.py`) | Yes |
| Model training `src/model` | 0 | none | Lint only  |

## Backend: functions without full test coverage

Most gaps are code that talks to a real outside service. The tests replace these with fakes,
so the real call itself is not exercised in CI (no cloud credentials or GPU in CI).

| Module (coverage) | Functions not fully tested | Why |
|---|---|---|
| `llm.py` (83%) | `GeminiJudge.__init__`, `ask`, `chat` | Real Vertex AI (Gemini) calls; tests use a fake judge |
| `ocr.py` (75%) | `read_array`, `read`, engine `__init__` | Load and run the real RapidOCR engine; tests use a fake reader |
| `pipeline/orchestrator.py` (87%) | `get_pipeline`, `_run_registry` | Builds the production pipeline from environment settings; tests inject fake stages |
| `model.py` (89%) | `download_gcs`, `find_run_dir`, `find_manifest` | Download the model from the GCS bucket and locate run files |
| `api.py` (88%) | error branches in `predict`, `predict_stream`, `work`, `_parse_crop_box` | Rare error paths (bad crop values, stage failures during streaming) |
| `__init__.py` (40%) | `main` | Command-line entry point, not used by the API |
| `taxonomy.py` (93%), `stages.py` (95%), others (95-99%) | single lines in `load_classes`, `_box`, `compute_registry_agreement` | Edge cases |

## Other packages

| Package | Gap |
|---|---|
| `src/data_pipeline` | `ingest.py` 12% (downloads the FGVC-Aircraft archive), `preprocess.py` 60% |
| `vertex` | The deployment gate (`gate_model`) and the new-data check are tested with a fake bucket. `retrain.yml` itself (image build, Vertex AI run, GKE rollout) needs cloud credentials and a GPU, so it is not exercised in CI |
| `src/model` | No unit tests. Training needs the dataset and a GPU; covered by Vertex AI runs instead |

## Re-run these numbers

```bash
cd src/app
uv run --locked --with pytest-cov pytest --cov=aeroid_app --cov-report=term-missing
```
