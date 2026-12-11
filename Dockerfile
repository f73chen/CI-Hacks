# One container for the hosted demo: the Next.js app (admin, doctor, nurse, patient) on $PORT, and the
# plan server (glycoguard-issue-pack/server.py) beside it on 8000, reached through /plan/ (app/next.config.mjs).
# Live AI needs CO_API_KEY in the host's environment variables, never in this file. With the key set, the
# guideline index is built when the container starts, and the patient view starts in live mode.
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt ./
COPY glycoguard-issue-pack/rag/requirements.txt ./rag-requirements.txt
RUN python3 -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt -r rag-requirements.txt
COPY app/package.json app/package-lock.json app/
RUN cd app && npm ci
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1 PLAN_SERVER=http://127.0.0.1:8000 NEXT_PUBLIC_DOCTOR_VIEW_URL=/plan/index.html MAIN_APP_URL= PATIENT_LIVE_ENABLED=1
RUN cd app && npm run build
CMD ["sh", "-c", "(cd glycoguard-issue-pack && if [ -n \"$CO_API_KEY\" ] && [ ! -f rag/index/meta.json ]; then /srv/.venv/bin/python -m rag.build_index || echo 'Guideline index not built, so guideline search is off'; fi; PORT=8000 HOST=127.0.0.1 exec /srv/.venv/bin/python server.py) & cd app && exec npx next start -H 0.0.0.0 -p ${PORT:-3000}"]
