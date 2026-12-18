# <img src="public/opencr-logo.png" width="40" valign="middle" alt=""> OpenCR · OCR for Turkish and archival documents

[Türkçe](README.tr.md) · [CDLI examples](https://cdli.ai/en/open-source/opencr) · [Wiki](https://github.com/cdliai/opencr/wiki) · [Contributors](https://cdli.ai/en/open-source/contributors?project=opencr)

OpenCR reads scanned PDFs and exports page and document records in Parquet format. Keep raw OCR, cleaned text, validation status and physical page numbers together for search and language research. The local stack uses DeepSeek-OCR-2 with vLLM. You can also connect an existing compatible model server.

## Try an example without a GPU

The [Anadolu OCR Corpus walkthrough](https://github.com/cdliai/opencr/wiki/Corpus) uses a public OpenCR export of 18,897 pages from 52 PDFs. Download the test split to see how a word split across lines on page 104 changes during cleanup. Automated checks flag pages for review. To measure transcription accuracy, compare against independent references using [character and word error rates](https://github.com/cdliai/opencr/wiki/Evaluation).

Run the [synthetic scoring controls](benchmarks/README.md) from the repository root with Python 3.11 or later. The missing fourth page is intentional.

```bash
python3 benchmarks/run.py benchmarks/fixtures/synthetic-gold.jsonl benchmarks/fixtures/synthetic-hypotheses.jsonl
```

## Extraction and export checks

On a text-only PDF page, OpenCR tries validated embedded text before rendering. Set `PREFER_EMBEDDED_TEXT=false` to force OCR. Pages containing images, short or damaged text still use the model. An extraction mode of `embedded_pdf_text` means zero model attempts and zero render DPI.

Inspect `quality.review` in the export manifest. A page count mismatch excludes the whole document. Failed, empty and severely contaminated pages are omitted from page records. Document text preserves empty positions. Warnings remain unless a hard flag applies. Original files stay in run storage for review.

[Compare three archived predictions on 50 Turkish pages](benchmarks/RESULTS.md).

## Quickstart

### Option 1 — Docker (NVIDIA GPU, primary path)

Requires Docker, an NVIDIA GPU, and the NVIDIA Container Toolkit.

```bash
docker compose up -d
```

At http://localhost:39672, choose **Documents → Upload PDFs**, select the document and click **Start run**. Inspect flagged pages in **Runs**.

### Option 2 — Remote model server

Use an OpenAI-compatible endpoint serving DeepSeek-OCR-2. If it requires a key, set `MODEL_API_KEY` in your environment before starting the app.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r ocr_pipeline/requirements.txt
HOST=127.0.0.1 MODEL_BACKEND=remote MODEL_SERVER_URL=https://your-endpoint ./scripts/start.sh
```

---

## Configuration

Configurable via environment variables (or a `.env` file):

| Variable             | Default                          | Description                                                                                       |
| -------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------- |
| `MODEL_BACKEND`      | `vllm`                           | `vllm` for the bundled NVIDIA model server, or `remote` for another OpenAI-compatible endpoint.   |
| `MODEL_SERVER_URL`   | `http://ocr-model:39671`         | Base URL for `vllm` / `remote` backends.                                                          |
| `MODEL_NAME`         | `deepseek-ai/DeepSeek-OCR-2`     | Model identifier.                                                                                 |
| `MODEL_API_KEY`      | `EMPTY`                          | API key for remote endpoints.                                                                     |
| `INPUT_DIR`          | `./input` (or `/data/input`)     | Where to read PDFs from.                                                                          |
| `OUTPUT_DIR`         | `./output` (or `/data/output`)   | Where artifacts and the SQLite DB land.                                                           |
| `HOST` / `PORT`      | `0.0.0.0` / `39672`              | Where the web console serves.                                                                     |
| `HF_OAUTH_CLIENT_ID` | unset                            | Enables "Sign in with HuggingFace" for the publish flow. See [HF OAuth setup](#hf-oauth-optional).|
| `APP_SESSION_SECRET` | random per process               | Cookie-signing secret. Set to a stable value in production.                                       |

---

## HuggingFace publishing

Completed runs can be pushed to a HuggingFace dataset repo. Two modes:

1. **Paste-token (default).** In the operator console, click **Publish to HuggingFace** and paste a HF write token. Or set `HF_TOKEN` in the server's environment to skip pasting.
2. **Sign in with HuggingFace (recommended for shared deployments).** Configure OAuth (below) and users sign in with their HF account. The publish flow then uses their personal token automatically. This is also how the operator console gets gated — without a session, the publish action is hidden.

### HF OAuth (optional)

1. Create an OAuth app at https://huggingface.co/settings/connected-applications/new with redirect URI `https://your-host/api/auth/callback` and scopes `openid profile write-repos`.
2. Set on the server:

```bash
export HF_OAUTH_CLIENT_ID=...
export HF_OAUTH_CLIENT_SECRET=...
export HF_OAUTH_REDIRECT_URI=https://your-host/api/auth/callback
export APP_SESSION_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
```

3. Restart. The console gains a **Sign in with HuggingFace** button in the topbar.

Published datasets are tagged `opencr` so they're discoverable via [HuggingFace's tag search](https://huggingface.co/datasets?other=opencr).

---

## Architecture

```
                ┌───────────────────────────────┐
                │      OCR pipeline (FastAPI)   │
   PDFs ─────►. │  ingest → render → OCR →      │   ──►  pages.parquet
                │  clean → validate → export    │        documents.parquet
                │  + operator console (Alpine)  │        manifest.json
                └──────────────┬────────────────┘
                               │ OpenAI-compatible
                               ▼
                ┌───────────────────────────────┐
                │  Model backend                │
                │  ┌─────────────────────────┐  │
                │  │ vLLM (NVIDIA, default)  │  │
                │  │ remote (OpenAI URL)     │  │
                │  └─────────────────────────┘  │
                └───────────────────────────────┘
```

State lives in SQLite + the filesystem. 
No external queue/broker is required for single-node operation. 
See [docs/architectural-overhaul-v2.md](./docs/architectural-overhaul-v2.md) for the long-form design.

---

## Development

```bash
make install         # create venv, install deps
make run             # start dev server with sensible defaults
make test            # run pytest suite
make lint            # ruff check
```

Tests live under `tests/`. UI is plain HTML + Alpine.js — no build step.

---

## Contributing

[Contribution priorities](https://github.com/cdliai/opencr/wiki/Roadmap) · [Open issues](https://github.com/cdliai/opencr/issues)

Contributions are welcome — bug reports, Turkish-language 
test fixtures, benchmarks against other OCR engines, deployment 
recipes, and documentation translations are 
especially useful. 

See [CONTRIBUTING.md](./CONTRIBUTING.md).

---

## License

Apache 2.0 — see [LICENSE](./LICENSE).

OpenCR is built and maintained by [cdli.ai](https://cdli.ai) to support Turkish-language LLM research and dataset curation.
