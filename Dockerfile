# Image-to-PBR API image
# Build: docker build -t image-to-pbr .
# Run:   docker run -p 8000:8000 -v pbr-data:/data image-to-pbr
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PBR_WORKDIR=/data

WORKDIR /app

# libgl/libglib are needed by Pillow on slim images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# CPU wheels keep the image small; swap the index URL for a CUDA build.
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu \
    && pip install -r requirements.txt

COPY pbr ./pbr
COPY docs ./docs
COPY web/dist ./web/dist

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"

CMD ["uvicorn", "pbr.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
