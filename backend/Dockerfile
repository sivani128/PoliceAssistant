FROM python:3.12-slim AS base

# Pango/HarfBuzz for WeasyPrint (correct Indic shaping) + Noto fonts for every supported script
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libffi8 shared-mime-info \
        fonts-noto-core fonts-noto-ui-core \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HOME=/tmp XDG_CACHE_HOME=/tmp
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Optional (not used by the default UI): automatic speaker detection model. To enable, uncomment:
# ADD https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM/resolve/main/voxceleb_resnet34_LM.onnx /models/voxceleb_resnet34_LM.onnx

COPY . .
RUN useradd --uid 10001 --create-home policeassistant && chown -R policeassistant /app
USER 10001

EXPOSE 8000
# Migrates, seeds demo users (demo mode only) and starts the API. On Kubernetes migrations run in a Job instead.
CMD ["sh", "scripts/start.sh"]
