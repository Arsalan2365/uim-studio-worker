# UniverseInMinute Studio — Pre-baked 100% CPU Runner (ZERO secrets inside!)
FROM mcr.microsoft.com/playwright/python:v1.50.0-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    UIM_DEPTH_MODEL_PATH=/opt/uim_models/depth_v2_small_int8.onnx

# System audio/video tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg fonts-dejavu-core fonts-liberation curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python runtime deps (shared across prepare, build_layout, relayout, render)
RUN pip install --no-cache-dir \
    playwright==1.50.0 \
    onnxruntime \
    google-api-python-client \
    google-auth \
    pillow \
    numpy \
    scipy

# Pre-bake Depth Anything V2 Small INT8 (27.3 MB) so zero run ever re-downloads it!
RUN mkdir -p /opt/uim_models && \
    curl -fsSL -A "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)" \
      "https://huggingface.co/onnx-community/depth-anything-v2-small-ONNX/resolve/a5e8f869c406feb1ed5c448838bf99a6c0017ab4/onnx/model_int8.onnx" \
      -o /opt/uim_models/depth_v2_small_int8.onnx && \
    ls -lh /opt/uim_models/depth_v2_small_int8.onnx

WORKDIR /workspace
