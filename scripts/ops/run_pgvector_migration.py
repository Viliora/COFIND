"""Apply scripts/ops/migrations/<file>.sql via DATABASE_URL (default: 001_pgvector_review_embeddings.sql).

Contoh Gemini: python scripts/ops/run_pgvector_migration.py 004_pgvector_review_embeddings_gemini.sql
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from db_backend import get_connection


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else '001_pgvector_review_embeddings.sql'
    sql_path = ROOT / 'scripts' / 'ops' / 'migrations' / name
    sql = sql_path.read_text(encoding='utf-8-sig')
    sql = '\n'.join(ln for ln in sql.splitlines() if not ln.lstrip().startswith('--'))
    conn = get_connection()
    try:
        cur = conn.cursor()
        for stmt in sql.split(';'):
            chunk = stmt.strip()
            if not chunk or chunk.startswith('--'):
                continue
            cur.execute(chunk)
        conn.commit()
        print('Migration applied:', sql_path.name)
    finally:
        conn.close()


if __name__ == '__main__':
    main()
