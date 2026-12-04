FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SADU_DATA_DIR=/app/data
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=cloud_ca \
    if [ -s /run/secrets/cloud_ca ]; then export PIP_CERT=/run/secrets/cloud_ca; fi && \
    pip install --no-cache-dir -r requirements.txt && \
    groupadd --system sadu && useradd --system --gid sadu sadu && \
    mkdir -p /app/data && chown sadu:sadu /app/data
COPY --chown=sadu:sadu app.py design.py store.py ./
COPY --chown=sadu:sadu static/ static/
COPY --chown=sadu:sadu templates/ templates/
USER sadu
EXPOSE 3000
CMD ["gunicorn", "--bind", "0.0.0.0:3000", "--workers", "1", "--threads", "4", "app:app"]
