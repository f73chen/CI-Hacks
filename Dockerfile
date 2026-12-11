# One container for the hosted demo: the Next.js app (admin, doctor, nurse, patient) on $PORT, and the
# plan server (glycoguard-issue-pack/server.py) beside it on 8000, reached through /plan/ (app/next.config.mjs).
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt ./
RUN python3 -m venv .venv && .venv/bin/pip install --no-cache-dir -r requirements.txt
COPY app/package.json app/package-lock.json app/
RUN cd app && npm ci
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1 PLAN_SERVER=http://127.0.0.1:8000 NEXT_PUBLIC_DOCTOR_VIEW_URL=/plan/index.html MAIN_APP_URL=
RUN cd app && npm run build
CMD ["sh", "-c", "(cd glycoguard-issue-pack && PORT=8000 HOST=127.0.0.1 /srv/.venv/bin/python server.py &) && cd app && exec npx next start -H 0.0.0.0 -p ${PORT:-3000}"]
