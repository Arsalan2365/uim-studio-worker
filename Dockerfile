# UniverseInMinute Studio — Pre-baked 100% CPU Runner (ZERO secrets inside!)
FROM mcr.microsoft.com/playwright/python:v1.50.0-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    UIM_DEPTH_MODEL_PATH=/opt/uim_models/depth_v2_small_int8.onnx \
    U2NET_HOME=/opt/uim_models/rembg \
    REMBG_HOME=/opt/uim_models/rembg \
    UIM_REMBG_MODEL_PATH=/opt/uim_models/rembg/models/u2netp/u2netp.onnx

# System audio/video tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg fontconfig fonts-dejavu-core fonts-liberation fonts-noto-core fonts-noto-cjk curl ca-certificates \
    && fc-cache -f \
    && fc-match ":lang=hi" && fc-match ":lang=ar" && fc-match ":lang=ja" \
    && rm -rf /var/lib/apt/lists/*

# Python runtime deps (shared across prepare, build_layout, relayout, render, cutout)
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && \
    rm -f /tmp/requirements.txt

# Pre-bake Depth Anything V2 Small INT8 (27.3 MB) so zero run ever re-downloads it!
# Pre-bake rembg u2netp.onnx (4.57 MB) in the exact rembg 2.0.91 path so zero run ever re-downloads it!
RUN mkdir -p /opt/uim_models /opt/uim_models/rembg/models/u2netp && \
    curl -fsSL -A "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)" \
      "https://huggingface.co/onnx-community/depth-anything-v2-small-ONNX/resolve/a5e8f869c406feb1ed5c448838bf99a6c0017ab4/onnx/model_int8.onnx" \
      -o /opt/uim_models/depth_v2_small_int8.onnx && \
    curl -fsSL -A "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)" \
      "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx" \
      -o /opt/uim_models/rembg/models/u2netp/u2netp.onnx && \
    ls -lh /opt/uim_models/depth_v2_small_int8.onnx /opt/uim_models/rembg/models/u2netp/u2netp.onnx

WORKDIR /workspace
