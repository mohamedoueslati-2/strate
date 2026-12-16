FROM pgvector/pgvector:1.0.0-pg18-trixie
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
  CMD pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"
