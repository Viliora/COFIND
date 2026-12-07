"""
Pipeline ulasan via gosom/google-maps-scraper untuk semua coffee_shops di DB.

Langkah:
  1. Ekspor URL Maps → data/gmaps_scraper_input.txt
  2. Jalankan binary/Docker scraper → data/gmaps_scraper_results.jsonl
  3. Konversi → data/google_reviews_snapshot.json
  4. (opsional) Impor: python import_google_reviews_from_snapshot.py

Contoh:
  python scripts/ingest/fetch_gmaps_scraper_reviews.py --export-only
  python scripts/ingest/fetch_gmaps_scraper_reviews.py --scrape-only --limit 2
  python scripts/ingest/fetch_gmaps_scraper_reviews.py --convert-only
  python scripts/ingest/fetch_gmaps_scraper_reviews.py --import-db
  python scripts/ingest/fetch_gmaps_scraper_reviews.py --limit 5
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / '.env')

from gmaps_scraper_bridge import (  # noqa: E402
    DEFAULT_INPUT_PATH,
    DEFAULT_RESULTS_PATH,
    DEFAULT_SCRAPER_EXE,
    DEFAULT_SCRAPER_GEO,
    SCRAPER_RELEASE_URL,
    apply_scraped_metadata_from_results,
    convert_results_to_snapshot,
    export_scraper_input,
)
from google_reviews_snapshot_import import (  # noqa: E402
    DEFAULT_SNAPSHOT_PATH,
    import_google_reviews_snapshot,
)


def _download_scraper_exe(dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    import urllib.request

    print(f'Mengunduh scraper → {dest}', file=sys.stderr)
    urllib.request.urlretrieve(SCRAPER_RELEASE_URL, dest)


def resolve_scraper_command(exe_path: Path) -> list[str]:
    if exe_path.is_file():
        return [str(exe_path)]
    docker = shutil.which('docker')
    if docker:
        return [
            docker,
            'run',
            '--rm',
            '-v',
            'gmaps-playwright-cache:/opt',
            '-v',
            f'{ROOT / "data"}:/data',
            'gosom/google-maps-scraper',
        ]
    raise FileNotFoundError(
        'Tidak ada binary scraper dan Docker tidak terpasang. '
        f'Unduh manual ke {exe_path} atau pasang Docker/WSL.'
    )


def run_scraper(
    input_path: str,
    results_path: str,
    *,
    concurrency: int,
    extra_reviews: bool,
    resume: bool,
    exe_path: Path,
) -> int:
    if not os.path.isfile(input_path):
        print(f'Input tidak ada: {input_path}', file=sys.stderr)
        return 1

    cmd_base = resolve_scraper_command(exe_path)
    is_docker = 'gosom/google-maps-scraper' in cmd_base

    if is_docker:
        in_file = '/data/' + os.path.basename(input_path)
        out_file = '/data/' + os.path.basename(results_path)
    else:
        in_file = input_path
        out_file = results_path

    cmd = [
        *cmd_base,
        '-input',
        in_file,
        '-results',
        out_file,
        '-json',
        '-depth',
        '1',
        '-c',
        str(max(1, concurrency)),
        '-exit-on-inactivity',
        '5m',
        '-lang',
        'id',
        '-geo',
        DEFAULT_SCRAPER_GEO,
    ]
    if extra_reviews:
        cmd.append('-extra-reviews')
    if resume:
        cmd.append('-resume')

    print('Menjalankan:', ' '.join(cmd), file=sys.stderr)
    proc = subprocess.run(cmd, cwd=str(ROOT))
    return int(proc.returncode)


def main() -> int:
    parser = argparse.ArgumentParser(
        description='Scrape ulasan Google Maps (gosom) untuk coffee_shops'
    )
    parser.add_argument('--place-id', help='Satu coffee_shops.place_id')
    parser.add_argument('--shop-ids', help='Daftar id dipisah koma')
    parser.add_argument('--limit', type=int, help='Batas jumlah toko')
    parser.add_argument(
        '-i',
        '--input',
        default=DEFAULT_INPUT_PATH,
        help='File input scraper',
    )
    parser.add_argument(
        '-r',
        '--results',
        default=DEFAULT_RESULTS_PATH,
        help='File output scraper (JSONL)',
    )
    parser.add_argument(
        '-o',
        '--output',
        default=DEFAULT_SNAPSHOT_PATH,
        help='Snapshot untuk impor Cofind',
    )
    parser.add_argument(
        '--scraper-exe',
        default=DEFAULT_SCRAPER_EXE,
        help='Path binary Windows (jika tidak pakai Docker)',
    )
    parser.add_argument('-c', '--concurrency', type=int, default=2)
    parser.add_argument('--no-extra-reviews', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--export-only', action='store_true')
    parser.add_argument('--scrape-only', action='store_true')
    parser.add_argument('--convert-only', action='store_true')
    parser.add_argument('--import-db', action='store_true', help='Impor snapshot setelah konversi')
    parser.add_argument(
        '--apply-metadata', action='store_true', help='Update phone/website/dll. dari hasil scraper'
    )
    parser.add_argument(
        '--download-exe', action='store_true', help='Unduh binary Windows ke tools/'
    )
    args = parser.parse_args()

    shop_ids = None
    if args.shop_ids:
        shop_ids = [int(x.strip()) for x in args.shop_ids.split(',') if x.strip()]

    exe_path = Path(args.scraper_exe)
    if args.download_exe and not exe_path.is_file():
        _download_scraper_exe(exe_path)

    standalone = not (
        args.export_only
        or args.scrape_only
        or args.convert_only
        or args.place_id
        or args.shop_ids
        or args.limit is not None
    )

    if standalone and args.import_db:
        do_export, do_scrape, do_convert = False, False, False
    elif standalone and args.apply_metadata:
        do_export, do_scrape, do_convert = False, False, False
    else:
        do_export = not (args.convert_only or (args.scrape_only and args.export_only))
        do_scrape = not (args.export_only or args.convert_only)
        do_convert = not (args.export_only or args.scrape_only)

    if args.export_only:
        do_export, do_scrape, do_convert = True, False, False
    elif args.scrape_only:
        do_export, do_scrape, do_convert = True, True, False
    elif args.convert_only:
        do_export, do_scrape = False, False

    summary: dict[str, object] = {}

    if do_export:
        exp = export_scraper_input(
            args.input,
            place_id=args.place_id,
            limit=args.limit,
            shop_ids=shop_ids,
        )
        summary['export'] = exp
        print(json.dumps(exp, ensure_ascii=False, indent=2))

    if do_scrape:
        if not exe_path.is_file() and not shutil.which('docker'):
            if not args.download_exe:
                try:
                    _download_scraper_exe(exe_path)
                except Exception as exc:
                    print(f'Gagal unduh binary: {exc}', file=sys.stderr)
                    return 1
        code = run_scraper(
            args.input,
            args.results,
            concurrency=args.concurrency,
            extra_reviews=not args.no_extra_reviews,
            resume=args.resume,
            exe_path=exe_path,
        )
        summary['scrape_exit_code'] = code
        if code != 0:
            return code

    if do_convert:
        if not os.path.isfile(args.results):
            print(f'Hasil scraper belum ada: {args.results}', file=sys.stderr)
            return 1
        conv = convert_results_to_snapshot(args.results, args.output)
        summary['convert'] = conv
        print(json.dumps(conv, ensure_ascii=False, indent=2))

    if args.apply_metadata and os.path.isfile(args.results):
        meta = apply_scraped_metadata_from_results(args.results)
        summary['metadata'] = meta
        print(json.dumps(meta, ensure_ascii=False, indent=2))

    if args.import_db and os.path.isfile(args.output):
        imp = import_google_reviews_snapshot(args.output)
        summary['import'] = imp
        print(json.dumps(imp, ensure_ascii=False, indent=2))
        if imp.get('errors'):
            return 1

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
