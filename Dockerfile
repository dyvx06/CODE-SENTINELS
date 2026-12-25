# Builds the web page, then the server that also serves it.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend .
RUN npm run build

FROM python:3.13-slim
# The app uses this command to start the sandbox containers.
COPY --from=docker:29-cli /usr/local/bin/docker /usr/local/bin/docker
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend .
ADD https://semgrep.dev/c/p/python rules/registry/python.yml
ADD https://semgrep.dev/c/p/javascript rules/registry/javascript.yml
COPY --from=web /web/dist /app/frontend/dist
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "warning"]
