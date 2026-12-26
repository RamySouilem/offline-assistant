# The web page and its API. The index and the search model are mounted at /data.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/ src/
RUN pip install --no-cache-dir .
COPY --from=web /web/dist web/
# Give memory back after each search instead of keeping it. Has to be set before Python starts.
ENV MALLOC_ARENA_MAX=2 \
    MALLOC_TRIM_THRESHOLD_=1000000 \
    MALLOC_MMAP_THRESHOLD_=1000000 \
    HF_HUB_OFFLINE=1 \
    ORT_DISABLE_TELEMETRY=1
USER 1000
CMD ["python", "-m", "assistant.server", "--data", "/data", "--web", "web"]
