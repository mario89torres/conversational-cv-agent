# Hugging Face Space (Docker) that runs YOUR copy of this template.
# 1. Change REPO_URL to your repository (it must be public).
# 2. In the Space settings, add the secret GEMINI_API_KEY.
# After you change your CV on GitHub, use "Factory rebuild" in the Space settings to pull it again.
FROM python:3.12-slim

ARG REPO_URL=https://github.com/YOUR_USER/YOUR_REPO
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
RUN git clone --depth 1 "$REPO_URL" . && pip install --no-cache-dir -r requirements.txt

ENV PYTHONUNBUFFERED=1 \
    GEMINI_MODELS=gemini-3.5-flash-lite \
    RATE_LIMIT_PER_MIN=10 \
    DAILY_REQUEST_CAP=300

EXPOSE 7860
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7860"]
