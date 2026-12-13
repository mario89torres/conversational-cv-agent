# Conversational CV Agent (Open-Responses & A2A Agent Card)

**Grounded, PII-Protected Conversational Profile Agent Exposing Standard `/v1/responses`, SSE Streaming, Prompt-Injection Defenses & `/.well-known/agent-card.json`**

[![FastAPI](https://img.shields.io/badge/API-FastAPI%20%2B%20SSE-009688?style=flat-square)](#api-contract)
[![Contract Tests](https://img.shields.io/badge/Tests-Pytest%20(MOCK__LLM=1)-4F46E5?style=flat-square)](#running-tests)
[![Docker](https://img.shields.io/badge/Container-Docker-0EA5E9?style=flat-square)](#quickstart)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](./LICENSE)

**[Chat with the live agent](https://toiram-mario-torres-cv-agent.hf.space)** · built for recruiters: ask about experience, projects and skills in English or Spanish.

**Want one for your own CV?** This repo is a template: upload your CV as a PDF, review the JSON it produces, and deploy. [Jump to the guide ↓](#make-your-own-cv-agent)

---

## Make Your Own CV Agent

You need Python 3.10+, a free [Google AI Studio](https://aistudio.google.com/apikey) key and your CV as a PDF.

**1. Copy the template.** Click **Use this template → Create a new repository** at the top of this page (keep it public if you want to host it on Hugging Face for free), then clone your copy:

```bash
git clone https://github.com/YOUR_USER/YOUR_REPO && cd YOUR_REPO
pip install -r requirements.txt
```

**2. Turn your PDF into the agent's CV.** Pick one:

- **Upload page:** run the app in setup mode, open <http://localhost:8000/setup>, drop your PDF, review the JSON and click *Save*.

  ```bash
  GEMINI_API_KEY=your_key SETUP_MODE=1 uvicorn app.main:app --reload
  ```

  On Windows PowerShell: `$env:GEMINI_API_KEY="your_key"; $env:SETUP_MODE="1"; uvicorn app.main:app --reload`

- **Command line:**

  ```bash
  GEMINI_API_KEY=your_key python -m app.cv_import my_cv.pdf   # writes app/cv.public.json
  ```

Gemini reads the PDF (columns and tables included) and fills the [CV schema](./docs/CV_SCHEMA.md). Then the code, not the model, removes emails, phone numbers, addresses and ID numbers, and keeps only URLs as public contact. **Read the result before publishing:** the model can summarize or misread. Your name, headline, links and example questions in the chat all come from that file; add `"preguntas_sugeridas": [...]` to choose the example questions.

**3. Check and try it.**

```bash
pytest -v                                        # fails if an email or phone number slipped through
GEMINI_API_KEY=your_key uvicorn app.main:app     # chat at http://localhost:8000
```

**4. Publish your CV.** Commit `app/cv.public.json` (never the PDF; `*.pdf` is already in `.gitignore`) and push.

**5. Deploy for free on Hugging Face Spaces.** Create a new Space with the **Docker → Blank** template, then upload the two files from [`deploy/huggingface/`](./deploy/huggingface/) (`Dockerfile` and `README.md`). In the `Dockerfile`, change `REPO_URL` to your repository. In the Space **Settings → Variables and secrets**, add the secret `GEMINI_API_KEY`. The Space builds and gives you a public link to share with recruiters. When you update your CV on GitHub, use **Settings → Factory rebuild**.

The root `Dockerfile` also works on Render, Railway or Fly.io (they inject `PORT`); set `GEMINI_API_KEY` there as a secret.

> `/setup` only exists when `SETUP_MODE=1`. Leave it off on any public deployment, or anyone could replace your CV.

---

## What This Project Demonstrates

Instead of wrapping an LLM in an ad-hoc chat endpoint, this service implements a **standards-compliant, production-hardened agent API** representing a candidate's public engineering profile (`app/cv.public.json`):

- **A2A Agent Discovery:** Serves `GET /.well-known/agent-card.json` declaring HTTP+JSON (`0.3.0`) and `open-responses` protocol bindings plus agent skills.
- **Recruiter chat UI (`GET /`):** a single static page that consumes the same public API with streaming, keeps the conversation only in the browser tab, and shows example questions (including one the CV cannot answer, to show abstention).
- **Open-Responses Contract (`POST /v1/responses`):** Returns all required schema fields, supports multi-turn structured inputs, and streams standard Server-Sent Events (`response.created` → `response.output_text.delta` → `response.completed`, or `response.failed` if the model drops mid-answer).
- **Real token streaming:** deltas are forwarded as Gemini produces them (`streamGenerateContent?alt=sse`), with fallback to the next model in `GEMINI_MODELS` if one fails before emitting text.
- **Defense-in-Depth Security:**
  - Ignores client-injected `system` messages and `instructions` (prompt-injection hardening).
  - Enforces payload size limits (`MAX_MESSAGES`, `MAX_INPUT_CHARS`), optional Bearer `API_KEY` authentication (`401`), per-IP sliding-window rate limiting (`429`), and a global `DAILY_REQUEST_CAP` that protects the API quota of a public demo.
  - Automated privacy contract test (`test_cv_public_has_no_private_data`) verifying zero email addresses or phone numbers exist in `app/cv.public.json`.
- **PDF → JSON import (`app/cv_import.py`):** Gemini reads the PDF natively and returns structured JSON; a deterministic scrubber then removes private contact data and validates the result before it ever reaches the agent.
- **Documented Evaluation Methodology:** See [`docs/Evaluation.md`](./docs/Evaluation.md) for grounding, abstention, and adversarial test criteria.

---

## Quickstart

```bash
pip install -r requirements.txt
MOCK_LLM=1 uvicorn app.main:app --reload
```

### Running Contract & Privacy Tests (Zero API Cost)

```bash
pytest -v
```

### Public demo deployment (Hugging Face Spaces)

The live demo is a Docker Space that clones this repository at a pinned commit and runs `uvicorn` on port 8000. Configuration:

| Setting | Where | Value |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Space **secret** | Google AI Studio key (never committed) |
| `GEMINI_MODELS` | Space variable or Dockerfile | preferred model first, fallback second |
| `RATE_LIMIT_PER_MIN` / `DAILY_REQUEST_CAP` | Dockerfile | per-IP and global daily limits |
| `PUBLIC_BASE_URL` | Dockerfile | public URL used in the agent card |

`API_KEY` stays empty on the public demo (a key in the page would be visible to everyone); abuse is bounded by the per-IP and daily limits instead.

### Docker

```bash
docker build -t conversational-cv-agent .
docker run -p 8000:8000 -e MOCK_LLM=1 conversational-cv-agent
```

---

## Author

**Mario Alberto Torres Cruz** — AI Systems Engineer & Agentic Workflow Architect
[LinkedIn](https://linkedin.com/in/mario-torres-toiram) · [GitHub](https://github.com/mario89torres) · Author of [*La IA Construye, el Humano Decide*](https://www.amazon.com.mx/dp/B0HDY9NYZ5)
