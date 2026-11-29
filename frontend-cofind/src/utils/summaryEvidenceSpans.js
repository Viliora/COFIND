const MIN_PHRASE_CHARS = 12;
const MIN_PHRASE_WORDS = 3;

function normalizeWs(text) {
  return String(text ?? '').trim().replace(/\s+/g, ' ');
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function flexPattern(phrase) {
  const parts = normalizeWs(phrase).split(' ').filter(Boolean).map(escapeRegExp);
  if (!parts.length) return null;
  return new RegExp(parts.join('\\s+'), 'gi');
}

function phraseCandidates(row) {
  const full = normalizeWs(row?.quote_full || row?.quote);
  const snippet = normalizeWs(row?.quote);
  const seen = new Set();
  const out = [];

  const add = (raw) => {
    const cleaned = normalizeWs(raw);
    if (cleaned.length < 6) return;
    const key = cleaned.toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    out.push(cleaned);
  };

  [full, snippet].forEach((source) => {
    if (!source) return;
    add(source);
    source.split(/(?<=[.!?])\s+/).forEach((clause) => add(clause));
  });

  return out.sort((a, b) => b.length - a.length);
}

const MIN_CONTENT_WORDS = 2;
const FUNCTION_WORDS = new Set([
  'yang', 'dan', 'atau', 'di', 'ke', 'dari', 'untuk', 'dengan', 'pada', 'ini', 'itu',
  'adalah', 'juga', 'karena', 'sehingga', 'serta', 'sangat', 'cukup', 'lebih', 'bisa',
  'ada', 'dalam', 'saat', 'tapi', 'namun', 'the', 'and', 'a', 'of', 'to', 'is', 'in',
  'menurut', 'ulasan', 'pengunjung', 'relevan', 'terkait',
]);

function contentWordCount(phrase) {
  const tokens = String(phrase).toLowerCase().match(/[\p{L}\p{N}_]+/gu) || [];
  return tokens.filter((t) => t.length > 2 && !FUNCTION_WORDS.has(t)).length;
}

function trimFunctionWordEdges(text, start, end) {
  const segment = text.slice(start, end);
  const words = [...segment.matchAll(/[\p{L}\p{N}_]+/gu)];
  if (!words.length) return null;
  let lo = 0;
  let hi = words.length - 1;
  while (lo < hi && FUNCTION_WORDS.has(words[lo][0].toLowerCase())) lo += 1;
  while (hi > lo && FUNCTION_WORDS.has(words[hi][0].toLowerCase())) hi -= 1;
  return [start + words[lo].index, start + words[hi].index + words[hi][0].length];
}

function overlaps(occupied, start, end) {
  return occupied.some(([a, b]) => !(end <= a || start >= b));
}

function buildSpansClient(summary, quotes) {
  const text = String(summary ?? '');
  const rows = (Array.isArray(quotes) ? quotes : []).filter((r) => r && typeof r === 'object');
  if (!text || !rows.length) return [];

  const candidates = [];
  rows.forEach((row) => {
    phraseCandidates(row).forEach((phrase) => {
      const words = phrase.split(/\s+/).filter(Boolean).length;
      if (phrase.length < MIN_PHRASE_CHARS && words < MIN_PHRASE_WORDS) return;
      candidates.push({ phrase, row, priority: phrase.length });
    });
  });
  candidates.sort((a, b) => b.priority - a.priority);

  const occupied = [];
  const spans = [];

  candidates.forEach(({ phrase, row }) => {
    const pattern = flexPattern(phrase);
    if (!pattern) return;
    let match;
    pattern.lastIndex = 0;
    // eslint-disable-next-line no-cond-assign
    while ((match = pattern.exec(text)) !== null) {
      const trimmed = trimFunctionWordEdges(text, match.index, match.index + match[0].length);
      if (!trimmed || contentWordCount(text.slice(trimmed[0], trimmed[1])) < MIN_CONTENT_WORDS) continue;
      const [start, end] = trimmed;
      if (overlaps(occupied, start, end)) continue;
      occupied.push([start, end]);
      spans.push({
        start,
        end,
        text: text.slice(start, end),
        evidence: {
          quote: normalizeWs(row.quote),
          quote_full: normalizeWs(row.quote_full || row.quote),
          review_id: row.review_id,
          author_name: row.author_name,
          reason: row.reason,
          pill: row.pill,
          rating: row.rating,
          rating_makanan: row.rating_makanan,
          rating_layanan: row.rating_layanan,
          rating_suasana: row.rating_suasana,
          has_photos: row.has_photos,
        },
      });
    }
  });

  spans.sort((a, b) => a.start - b.start);
  return spans;
}

export function resolveSummaryEvidenceSpans(rec, summaryText) {
  const fromApi = rec?.summary_evidence_spans;
  if (Array.isArray(fromApi) && fromApi.length) {
    return fromApi
      .filter((s) => Number.isFinite(s?.start) && Number.isFinite(s?.end) && s.end > s.start)
      .sort((a, b) => a.start - b.start);
  }
  const quotes = rec?.supporting_evidence?.modal_display_quotes || [];
  return buildSpansClient(summaryText, quotes);
}