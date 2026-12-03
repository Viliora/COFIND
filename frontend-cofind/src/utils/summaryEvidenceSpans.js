// Garis bawah hanya untuk span yang sudah diverifikasi backend: potongan ringkasan tertelusur
// ke kutipan ulasan dan klausa sumbernya mendukung kueri pengguna. Tidak ada pembangunan
// span di klien, supaya tidak ada garis bawah tanpa bukti.
export function resolveSummaryEvidenceSpans(rec) {
  const fromApi = rec?.summary_evidence_spans;
  if (!Array.isArray(fromApi)) return [];
  return fromApi
    .filter((s) => Number.isFinite(s?.start) && Number.isFinite(s?.end) && s.end > s.start)
    .sort((a, b) => a.start - b.start);
}
