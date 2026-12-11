# Rögzített (pinned) alap image verzió -> reprodukálható build
FROM python:3.12.8-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Előbb csak a függőségek -> jobb layer cache
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

# Ne rootként fusson
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 5000

# Image-szintű healthcheck (a stack.yml felülírhatja). curl helyett Python,
# mert a slim image-ben nincs curl.
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:5000/api/health', timeout=2).status==200 else 1)"

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "app:app"]
