FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY backcheck backcheck
RUN pip install --no-cache-dir .
ENV BACKCHECK_DB=/data/backcheck.db
VOLUME /data
RUN useradd -m app && mkdir /data && chown app /data
USER app
# The API has no login: publish the port on 127.0.0.1 only.
CMD ["sh", "-c", "test -n \"$BACKCHECK_TOKEN\" || { echo 'Set BACKCHECK_TOKEN'; exit 1; }; exec uvicorn backcheck.api:app --host 0.0.0.0 --port 8000"]
