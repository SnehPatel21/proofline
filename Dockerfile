# The site and the API that answers it, in one container.
#
#   docker build -t proofline .
#   docker run --rm -p 127.0.0.1:8000:8000 -v proofline:/data --add-host=host.docker.internal:host-gateway proofline
#
# The large language models are not inside. They need a graphics card, so they run in Ollama on the computer itself.
# Without them the typed checks still work, and those can only object: nothing gets approved.

FROM node:24-slim AS site
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . /app
RUN NEXT_PUBLIC_API=same-origin npm run build

FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src src
RUN pip install --no-cache-dir -e ".[server,pdf,models]"
COPY starter starter
COPY benchmark benchmark
COPY evals evals
COPY --from=site /app/web/out web/out
RUN useradd --create-home proofline && install -d -o proofline /data
USER proofline
ENV PROOFLINE_DB=/data/runs.db PROOFLINE_CACHE=/data/cache PROOFLINE_OLLAMA=http://host.docker.internal:11434
VOLUME /data
EXPOSE 8000
HEALTHCHECK CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]
CMD ["proofline", "serve", "--host", "0.0.0.0"]
