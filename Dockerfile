FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: -r requirements.txt

COPY backend/*.py backend/calibration.json ./backend/
COPY frontend/ ./frontend/
COPY results/summary.json results/trials.csv results/robustness.png ./results/

USER 65532:65532
EXPOSE 8000
CMD ["/bin/sh", "-c", "exec python -m uvicorn backend.main:app --host 0.0.0.0 --port \"$PORT\""]
