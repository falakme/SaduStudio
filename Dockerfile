FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SADU_DATA_DIR=/app/data
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=bind,source=vendor/wheels,target=/wheels \
    pip install --disable-pip-version-check --no-index --find-links=/wheels -r requirements.txt && \
    groupadd --system sadu && useradd --system --gid sadu sadu && \
    mkdir -p /app/data && chown sadu:sadu /app/data
COPY --chown=sadu:sadu app.py design.py store.py locales.py marketplace_services.py inspection.py addresses.py address-rules.json ./
COPY --chown=sadu:sadu gunicorn.conf.py ./
COPY --chown=sadu:sadu static/ static/
COPY --chown=sadu:sadu templates/ templates/
ARG SADU_RELEASE=development
LABEL org.opencontainers.image.revision=$SADU_RELEASE
ENV SADU_RELEASE=$SADU_RELEASE
USER sadu
EXPOSE 3000
CMD ["gunicorn", "--config", "gunicorn.conf.py", "--no-control-socket", "--bind", "0.0.0.0:3000", "--workers", "1", "--worker-class", "gevent", "--worker-connections", "1000", "app:app"]
