# Build the Flutter Web frontend.
FROM ghcr.io/cirruslabs/flutter:stable AS frontend-build

WORKDIR /build/Frontend
COPY Frontend/pubspec.yaml Frontend/pubspec.lock ./
RUN flutter pub get
COPY Frontend/ ./
RUN flutter build web --release --base-href /

# Run FastAPI and serve the compiled Flutter files from one container/domain.
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production \
    DATA_DIR=/data \
    PORT=8000

WORKDIR /app/Backend

COPY Backend/app/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY Backend/ ./
COPY --from=frontend-build /build/Frontend/build/web ./web

RUN mkdir -p /data/reminders

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
