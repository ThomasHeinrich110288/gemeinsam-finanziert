# gemeinsam finanziert — Container-Image.
# Betrieb: EIN uvicorn-Worker (SQLite-Auslegung, KONZEPT §18), DB im Volume /data.
FROM python:3.15-slim

RUN useradd --create-home --uid 1000 gf \
    && install -d -o gf -g gf /data

WORKDIR /app
COPY pyproject.toml README.md LICENSE THIRD_PARTY.md ./
COPY gemeinsam_finanziert ./gemeinsam_finanziert
RUN pip install --no-cache-dir .

USER gf
ENV GF_DB=/data/gemeinsam-finanziert.db
VOLUME /data
EXPOSE 8000

# slim-Image hat kein curl — der Healthcheck nutzt die Standardbibliothek.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"

# --no-access-log: Zugangs-Links stehen im URL-Pfad und gehören nicht in Logs.
CMD ["uvicorn", "gemeinsam_finanziert.app:app", \
     "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log"]
