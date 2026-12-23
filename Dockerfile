FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && groupadd -g 10001 scp && useradd -r -u 10001 -g scp scp
COPY scp/ scp/
COPY server/ server/
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "server.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--limit-concurrency", "32", "--timeout-keep-alive", "5", "--no-proxy-headers"]
