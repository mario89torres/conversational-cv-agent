# Conversational CV Agent (Open-Responses & A2A Agent Card)

**Grounded, PII-Protected Conversational Profile Agent Exposing Standard `/v1/responses`, SSE Streaming, Prompt-Injection Defenses & `/.well-known/agent-card.json`**

[![FastAPI](https://img.shields.io/badge/API-FastAPI%20%2B%20SSE-009688?style=flat-square)](#api-contract)
[![Contract Tests](https://img.shields.io/badge/Tests-Pytest%20(MOCK__LLM=1)-4F46E5?style=flat-square)](#running-tests)
[![Docker](https://img.shields.io/badge/Container-Docker-0EA5E9?style=flat-square)](#quickstart)
[![License: MIT](https://img.shields.io/badge/License-MIT-10B981?style=flat-square)](./LICENSE)

---

## What This Project Demonstrates

Instead of wrapping an LLM in an ad-hoc chat endpoint, this service implements a **standards-compliant, production-hardened agent API** representing a candidate's public engineering profile (`app/cv.public.json`):

- **A2A Agent Discovery:** Serves `GET /.well-known/agent-card.json` declaring HTTP+JSON (`0.3.0`) and `open-responses` protocol bindings plus agent skills.
- **Open-Responses Contract (`POST /v1/responses`):** Returns all required schema fields, supports multi-turn structured inputs, and streams standard Server-Sent Events (`response.created` → `response.output_text.delta` → `response.completed`).
- **Defense-in-Depth Security:**
  - Ignores client-injected `system` messages and `instructions` (prompt-injection hardening).
  - Enforces payload size limits (`MAX_MESSAGES`, `MAX_INPUT_CHARS`), optional Bearer `API_KEY` authentication (`401`), and per-IP sliding-window rate limiting (`429`).
  - Automated privacy contract test (`test_cv_public_has_no_private_data`) verifying zero email addresses or phone numbers exist in `app/cv.public.json`.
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

### Docker

```bash
docker build -t conversational-cv-agent .
docker run -p 8000:8000 -e MOCK_LLM=1 conversational-cv-agent
```

---

## Author

**Mario Alberto Torres Cruz** — AI Systems Engineer & Agentic Workflow Architect
[LinkedIn](https://linkedin.com/in/mario-torres-toiram) · [GitHub](https://github.com/mario89torres) · Author of [*La IA Construye, el Humano Decide*](https://www.amazon.com.mx/dp/B0HDY9NYZ5)
