# Offline, deterministic AmpCrew benchmark environment.
# Base image pinned by local image digest (python:3.11-slim, multi-arch index digest).
FROM python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AMP_APP=/app \
    PIP_NO_INDEX=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd --gid 10001 amp \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin amp

WORKDIR /app
COPY app/ /app/

RUN chmod +x /app/tools/selfcheck.py \
    && find /app -name "__pycache__" -type d -prune -exec rm -rf {} + \
    && chown -R 10001:10001 /app \
    && chmod -R a-w /app/legacy /app/seed /app/tools

USER 10001:10001

ENTRYPOINT ["/usr/local/bin/python3"]
CMD ["/app/tools/selfcheck.py"]
