FROM postgres:18-alpine
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
  CMD pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"
