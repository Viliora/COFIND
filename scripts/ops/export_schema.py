"""
Ekspor skema database Cofind ke `scripts/ops/schema.sql` (hanya membaca katalog Postgres).

Dipakai untuk membuat ulang database dari nol tanpa riwayat migrasi. Skrip hanya membaca
`pg_catalog` lewat sesi read-only, jadi aman dijalankan ke database produksi.

Isi berurutan: ekstensi, sequence, fungsi, tabel, constraint, foreign key, index, trigger,
row level security, lalu policy. Urutan dan format dibuat deterministik supaya ekspor ulang
hanya menghasilkan diff bila skema benar-benar berubah.

Tidak diekspor: data, GRANT (Supabase memberi hak default pada tabel baru), ekstensi bawaan
Supabase (plpgsql, pg_stat_statements, supabase_vault), dan event trigger Supabase.

Pakai:
  python scripts/ops/export_schema.py               # tulis scripts/ops/schema.sql
  python scripts/ops/export_schema.py --stdout      # cetak saja
  python scripts/ops/export_schema.py --check       # exit 1 bila file berbeda dari database
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Sequence

import psycopg2
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / 'scripts' / 'ops' / 'schema.sql'
SCHEMA = 'public'
# Ekstensi bawaan platform Supabase; tidak perlu dibuat ulang.
SKIP_EXTENSIONS = ('plpgsql', 'pg_stat_statements', 'supabase_vault')

HEADER = """\
-- Cofind: skema database lengkap (PostgreSQL 17 + pgvector, Supabase).
--
-- Dibuat oleh scripts/ops/export_schema.py dari katalog database. Jangan diedit tangan;
-- jalankan ulang skrip itu setelah skema berubah.
--
-- Pemakaian: jalankan file ini di database kosong untuk setup baru (search_path bawaan
-- Supabase: public, extensions). File bernomor di scripts/ops/migrations/ adalah riwayat
-- perubahan, bukan langkah setup tambahan.
--
-- Tidak termasuk: data, GRANT, ekstensi bawaan Supabase, dan event trigger Supabase.

SET check_function_bodies = false;
"""


def _connect():
    load_dotenv(ROOT / '.env')
    url = os.getenv('DATABASE_URL') or os.getenv('SUPABASE_DB_URL')
    if not url:
        raise SystemExit('DATABASE_URL (atau SUPABASE_DB_URL) belum diisi di .env')
    conn = psycopg2.connect(url)
    conn.set_session(readonly=True, autocommit=True)
    with conn.cursor() as cur:
        # Nama objek di schema public dan extensions ditulis tanpa awalan schema.
        cur.execute('SET search_path = public, extensions')
    return conn


def _rows(cur, sql: str, params: Sequence = ()) -> List[tuple]:
    cur.execute(sql, params)
    return cur.fetchall()


def _unqualify(sql: str) -> str:
    """Hapus awalan `public.` yang selalu ditambahkan pg_get_indexdef/functiondef/triggerdef."""
    return re.sub(r'\bpublic\.', '', sql)


def _ident(name: str) -> str:
    return name if re.fullmatch(r'[a-z_][a-z0-9_]*', name) else '"' + name.replace('"', '""') + '"'


def _extensions(cur) -> List[str]:
    rows = _rows(
        cur,
        """
        SELECT e.extname, n.nspname
        FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace
        WHERE e.extname <> ALL(%s)
        ORDER BY e.extname
        """,
        (list(SKIP_EXTENSIONS),),
    )
    return [
        f'CREATE EXTENSION IF NOT EXISTS {_ident(name)} WITH SCHEMA {_ident(schema)};'
        for name, schema in rows
    ]


def _standalone_sequences(cur) -> List[tuple]:
    """Sequence milik kolom serial (bukan identity); sequence identity dibuat otomatis."""
    return _rows(
        cur,
        """
        SELECT s.schemaname, s.sequencename, s.data_type::text, s.start_value, s.min_value,
               s.max_value, s.increment_by, s.cache_size,
               t.relname, a.attname
        FROM pg_sequences s
        JOIN pg_class sc ON sc.relname = s.sequencename
             AND sc.relnamespace = to_regnamespace(s.schemaname)
        JOIN pg_depend d ON d.objid = sc.oid AND d.classid = 'pg_class'::regclass
             AND d.refclassid = 'pg_class'::regclass AND d.deptype = 'a'
        JOIN pg_class t ON t.oid = d.refobjid
        JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = d.refobjsubid
        WHERE s.schemaname = %s
        ORDER BY s.sequencename
        """,
        (SCHEMA,),
    )


def _sequences(seqs: List[tuple]) -> List[str]:
    return [
        f'CREATE SEQUENCE IF NOT EXISTS {_ident(name)} AS {dtype} START WITH {start} '
        f'INCREMENT BY {inc} MINVALUE {mn} MAXVALUE {mx} CACHE {cache};'
        for _schema, name, dtype, start, mn, mx, inc, cache, _t, _c in seqs
    ]


def _functions(cur) -> List[str]:
    rows = _rows(
        cur,
        """
        SELECT p.proname, pg_get_functiondef(p.oid)
        FROM pg_proc p
        WHERE p.pronamespace = %s::regnamespace
          AND p.prokind = 'f'
          AND p.prorettype <> 'event_trigger'::regtype
          AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.objid = p.oid AND d.deptype = 'e')
        ORDER BY p.proname, p.oid::regprocedure::text
        """,
        (SCHEMA,),
    )
    return [_unqualify(definition).rstrip() + ';' for _name, definition in rows]


def _tables(cur) -> List[str]:
    tables = _rows(
        cur,
        """
        SELECT c.oid, c.relname FROM pg_class c
        WHERE c.relnamespace = %s::regnamespace AND c.relkind IN ('r', 'p')
        ORDER BY c.relname
        """,
        (SCHEMA,),
    )
    out: List[str] = []
    for oid, name in tables:
        cols = _rows(
            cur,
            """
            SELECT a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull,
                   a.attidentity, a.attgenerated, pg_get_expr(d.adbin, d.adrelid)
            FROM pg_attribute a
            LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE a.attrelid = %s AND a.attnum > 0 AND NOT a.attisdropped
            ORDER BY a.attnum
            """,
            (oid,),
        )
        lines = []
        for col, typ, notnull, identity, generated, default in cols:
            parts = [f'  {_ident(col)} {typ}']
            if generated == 's':
                parts.append(f'GENERATED ALWAYS AS ({default}) STORED')
            elif identity == 'a':
                parts.append('GENERATED ALWAYS AS IDENTITY')
            elif identity == 'd':
                parts.append('GENERATED BY DEFAULT AS IDENTITY')
            elif default is not None:
                parts.append(f'DEFAULT {default}')
            if notnull:
                parts.append('NOT NULL')
            lines.append(' '.join(parts))
        out.append(f'CREATE TABLE IF NOT EXISTS {_ident(name)} (\n' + ',\n'.join(lines) + '\n);')
    return out


def _owned_by(seqs: List[tuple]) -> List[str]:
    return [
        f'ALTER SEQUENCE {_ident(name)} OWNED BY {_ident(table)}.{_ident(col)};'
        for _s, name, _d, _a, _b, _c, _e, _f, table, col in seqs
    ]


def _constraints(cur, foreign: bool) -> List[str]:
    kinds = ('f',) if foreign else ('p', 'u', 'c', 'x')
    rows = _rows(
        cur,
        """
        SELECT c.relname, k.conname, pg_get_constraintdef(k.oid)
        FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
        WHERE c.relnamespace = %s::regnamespace AND k.contype = ANY(%s)
        ORDER BY c.relname, array_position(ARRAY['p','u','x','c','f'], k.contype::text), k.conname
        """,
        (SCHEMA, list(kinds)),
    )
    return [
        f'ALTER TABLE ONLY {_ident(table)} ADD CONSTRAINT {_ident(name)} {definition};'
        for table, name, definition in rows
    ]


def _indexes(cur) -> List[str]:
    rows = _rows(
        cur,
        """
        SELECT i.indexrelid::regclass::text, pg_get_indexdef(i.indexrelid)
        FROM pg_index i JOIN pg_class c ON c.oid = i.indrelid
        WHERE c.relnamespace = %s::regnamespace
          AND NOT EXISTS (
              SELECT 1 FROM pg_constraint k
              WHERE k.conindid = i.indexrelid AND k.contype IN ('p', 'u', 'x')
          )
        ORDER BY c.relname, i.indexrelid::regclass::text
        """,
        (SCHEMA,),
    )
    return [_unqualify(definition) + ';' for _name, definition in rows]


def _triggers(cur) -> List[str]:
    rows = _rows(
        cur,
        """
        SELECT c.relname, t.tgname, pg_get_triggerdef(t.oid)
        FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        WHERE c.relnamespace = %s::regnamespace AND NOT t.tgisinternal
        ORDER BY c.relname, t.tgname
        """,
        (SCHEMA,),
    )
    return [_unqualify(definition) + ';' for _t, _n, definition in rows]


def _rls(cur) -> List[str]:
    rows = _rows(
        cur,
        """
        SELECT c.relname FROM pg_class c
        WHERE c.relnamespace = %s::regnamespace AND c.relkind IN ('r', 'p') AND c.relrowsecurity
        ORDER BY c.relname
        """,
        (SCHEMA,),
    )
    return [f'ALTER TABLE {_ident(name)} ENABLE ROW LEVEL SECURITY;' for (name,) in rows]


def _policies(cur) -> List[str]:
    rows = _rows(
        cur,
        """
        SELECT tablename, policyname, permissive, roles::text[], cmd, qual, with_check
        FROM pg_policies WHERE schemaname = %s
        ORDER BY tablename, policyname
        """,
        (SCHEMA,),
    )
    out = []
    for table, name, permissive, roles, cmd, qual, check in rows:
        stmt = f'CREATE POLICY {_ident(name)} ON {_ident(table)}'
        if permissive == 'RESTRICTIVE':
            stmt += ' AS RESTRICTIVE'
        stmt += f' FOR {cmd} TO {", ".join(roles)}'
        if qual:
            stmt += f' USING ({qual})'
        if check:
            stmt += f' WITH CHECK ({check})'
        out.append(stmt + ';')
    return out


def build_schema_sql(conn) -> str:
    with conn.cursor() as cur:
        seqs = _standalone_sequences(cur)
        sections: Dict[str, List[str]] = {
            'Ekstensi': _extensions(cur),
            'Sequence (kolom serial)': _sequences(seqs),
            'Fungsi': _functions(cur),
            'Tabel': _tables(cur),
            'Kepemilikan sequence': _owned_by(seqs),
            'Primary key, unique, dan check': _constraints(cur, foreign=False),
            'Foreign key': _constraints(cur, foreign=True),
            'Index': _indexes(cur),
            'Trigger': _triggers(cur),
            'Row level security': _rls(cur),
            'Policy': _policies(cur),
        }
    parts = [HEADER]
    for title, statements in sections.items():
        if not statements:
            continue
        parts.append(f'-- {"-" * 70}\n-- {title}\n-- {"-" * 70}\n')
        parts.append('\n\n'.join(statements) + '\n')
    return '\n'.join(parts)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Ekspor skema Cofind ke schema.sql (read-only).')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--stdout', action='store_true', help='cetak ke layar, jangan tulis file')
    parser.add_argument('--check', action='store_true', help='exit 1 bila file beda dari database')
    args = parser.parse_args(argv)

    conn = _connect()
    try:
        text = build_schema_sql(conn)
    finally:
        conn.close()

    if args.stdout:
        sys.stdout.write(text)
        return 0
    if args.check:
        current = args.output.read_text(encoding='utf-8') if args.output.exists() else ''
        if current.replace('\r\n', '\n') != text:
            print(f'{args.output} berbeda dari database; jalankan ulang tanpa --check.')
            return 1
        print('schema.sql sudah sama dengan database.')
        return 0
    args.output.write_text(text, encoding='utf-8', newline='\n')
    print(f'Menulis {args.output} ({text.count(chr(10))} baris).')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
