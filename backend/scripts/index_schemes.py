# backend/scripts/index_schemes.py
#
# Safe one-time / on-demand CLI command to index existing scheme records into
# Supabase pgvector via LlamaIndex without reindexing on every application startup.
#
# Usage (from backend/):
#   .\venv\Scripts\python.exe scripts\index_schemes.py

import os
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.db import close_pool, init_db_engine
from app.services import rag_service


def main() -> None:
    init_db_engine()
    try:
        stats = rag_service.sync_scheme_embeddings()
        print(f"[index_schemes] Completed LlamaIndex pgvector sync: {stats}")
    finally:
        close_pool()


if __name__ == "__main__":
    main()
