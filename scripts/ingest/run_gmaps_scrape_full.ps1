# Scrape penuh 59 toko + konversi + impor DB (~30–45 menit). Jalankan dari root repo.
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root

$Log = Join-Path $Root "data\gmaps_scrape_run.log"
function Log($msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Add-Content -Path $Log -Value $line -Encoding utf8
    Write-Host $line
}

Log "=== Mulai pipeline gmaps scrape ==="

Log "1/5 export input"
python scripts/ingest/fetch_gmaps_scraper_reviews.py --export-only
if ($LASTEXITCODE -ne 0) { Log "EXPORT gagal"; exit $LASTEXITCODE }

Log "2/5 scrape (resume, -c 2) — ini yang paling lama"
$Exe = Join-Path $Root "tools\google_maps_scraper-1.19.0-windows-amd64.exe"
if (-not (Test-Path $Exe)) {
    python scripts/ingest/fetch_gmaps_scraper_reviews.py --download-exe --export-only | Out-Null
}
& $Exe `
    -input (Join-Path $Root "data\gmaps_scraper_input.txt") `
    -results (Join-Path $Root "data\gmaps_scraper_results.jsonl") `
    -json -depth 1 -c 2 -exit-on-inactivity 5m -lang id -geo -0.026330,109.342503 -extra-reviews -resume
if ($LASTEXITCODE -ne 0) { Log "SCRAPE gagal exit=$LASTEXITCODE"; exit $LASTEXITCODE }

Log "3/5 convert snapshot"
python scripts/ingest/fetch_gmaps_scraper_reviews.py --convert-only
if ($LASTEXITCODE -ne 0) { Log "CONVERT gagal"; exit $LASTEXITCODE }

Log "4/5 apply metadata"
python scripts/ingest/fetch_gmaps_scraper_reviews.py --apply-metadata
if ($LASTEXITCODE -ne 0) { Log "METADATA gagal"; exit $LASTEXITCODE }

Log "5/5 import reviews ke DB"
python import_google_reviews_from_snapshot.py --path data/google_reviews_snapshot.json
if ($LASTEXITCODE -ne 0) { Log "IMPORT gagal"; exit $LASTEXITCODE }

Log "=== Selesai ==="