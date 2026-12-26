# The app for a server: the built UI and the API in one image. See docs/server.md.
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
RUN pip install --no-cache-dir --root-user-action=ignore uv==0.11.32
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
COPY personal_finance/ personal_finance/
RUN uv sync --locked --no-dev --no-cache
COPY --from=web /web/dist/web/browser web/dist/web/browser

# The code belongs to root and the app doesn't run as root, so nothing it runs can change it.
RUN useradd --uid 10001 --no-create-home app && install -d -o app -g app /data
USER app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PF_DATA_DIR=/data HOME=/data
VOLUME /data
EXPOSE 8000
CMD ["personal-finance", "--host", "0.0.0.0", "--no-browser"]
