#!/bin/bash
# entrypoint.sh — runs as root, fixes volume permissions, then drops to appuser
set -e

# Fix ownership of the mounted SQLite volume directory so appuser can write
chown -R appuser:appuser /app/db 2>/dev/null || true
chmod 755 /app/db 2>/dev/null || true

echo "✅ Volume permissions fixed (owner: $(stat -c '%U' /app/db))"

# Drop to appuser and exec the app
exec gosu appuser python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 1
