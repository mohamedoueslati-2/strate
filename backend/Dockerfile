FROM mwader/static-ffmpeg:7.1.1@sha256:11a44711684c0b9f754c047dcd64235b8b52deab251bd0e0a86f22faa160749c AS media
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STRATE_DATA_DIR=/data HF_HOME=/data/hf OMP_NUM_THREADS=2
WORKDIR /app/backend
COPY backend/requirements.txt /tmp/requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=cache,id=strate-py312,target=/wheels \
    (test -n "$(ls /wheels)" && pip install --no-index --find-links=/wheels -r /tmp/requirements.txt) \
    || pip install --timeout 120 -r /tmp/requirements.txt
COPY --from=media /ffmpeg /ffprobe /usr/local/bin/
RUN mkdir /data && chown 10001:10001 /data
COPY backend/atelier atelier
COPY examples /app/examples
USER 10001:10001
EXPOSE 8010
CMD ["python","-m","uvicorn","atelier.main:app","--host","0.0.0.0","--port","8010"]
