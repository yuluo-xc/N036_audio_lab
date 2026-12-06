FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 ffmpeg && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md ./
COPY audio_watermark ./audio_watermark
RUN pip install --no-cache-dir . && useradd --create-home lab && mkdir /app/outputs && chown -R lab:lab /app/outputs
USER lab
ENV PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/n036-matplotlib
EXPOSE 8000
CMD ["python", "-m", "audio_watermark", "serve", "--host", "0.0.0.0", "--port", "8000", "--workdir", "/app/outputs/web"]
