"""
Query Intent Classifier: memilih strategi penelusuran di tahap paling awal.

Tiga strategi:
  - ``sparse`` (BM25 saja): kueri kaku dan pasti, misalnya fasilitas konkret
    ("ada musholla", "buka 24 jam"), nama toko, atau lokasi nyata tanpa ekspektasi suasana.
  - ``hybrid`` (BM25 + dense, digabung RRF): kueri yang memuat ekspektasi suasana atau
    aktivitas, termasuk gabungan tempat nyata + suasana.
  - ``dense`` (embedding saja): kueri tanpa jangkar leksikal sama sekali (semua kata
    bersifat kiasan sehingga BM25 tidak punya token untuk dicari).

Klasifikasi bersifat deterministik (aturan + leksikon yang sudah ada di repo), tanpa
panggilan LLM, sehingga biayanya hanya beberapa milidetik. Kasus ragu selalu jatuh ke
``hybrid`` sebagai pilihan paling aman bagi akurasi. ``hybrid_retrieval`` juga
melengkapi lajur lain bila strategi satu lajur menghasilkan terlalu sedikit kandidat.

Env:
  COFIND_QUERY_INTENT_ROUTING      aktifkan routing (default true; false = selalu hybrid)
  COFIND_INTENT_MIN_CANDIDATES     kandidat minimum lajur tunggal sebelum fallback (default 3)
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from slang_normalize import normalize_text_with_slang

MODE_SPARSE = 'sparse'
MODE_DENSE = 'dense'
MODE_HYBRID = 'hybrid'
VALID_MODES = (MODE_SPARSE, MODE_DENSE, MODE_HYBRID)

# Pill fasilitas yang sebenarnya ekspektasi suasana, bukan fakta yang bisa dipastikan.
AMBIENCE_PILLS: FrozenSet[str] = frozenset({'suasana_tenang'})

# Kata suasana/rasa yang tidak tercakup pill tetapi menandakan kebutuhan semantik.
VIBE_TERMS: Tuple[str, ...] = (
    'suasana', 'suasananya', 'vibe', 'vibes', 'nuansa', 'atmosfer', 'ambience',
    'tenang', 'sepi', 'kalem', 'cozy', 'nyaman', 'homey', 'hangat', 'santai', 'adem',
    'teduh', 'estetik', 'aesthetic', 'estetis', 'instagramable', 'instagrammable',
    'aestetik', 'romantis', 'healing', 'menyendiri', 'syahdu', 'asri', 'hijau',
    'minimalis', 'vintage', 'rame', 'ramai', 'hidup', 'seru', 'fokus', 'kondusif',
)

# Penanda lokasi umum (selain nama jalan/kelurahan yang diturunkan dari alamat toko).
PLACE_MARKERS: Tuple[str, ...] = (
    'jl', 'jln', 'jalan', 'gang', 'gg', 'komplek', 'komp', 'perumahan', 'mall',
    'kampus', 'untan', 'polnep', 'bundaran', 'simpang', 'kecamatan', 'kelurahan',
    'dekat', 'sekitar', 'daerah', 'kawasan', 'seberang', 'samping',
)

# Kata umum di nama toko; tidak cukup untuk menyimpulkan kueri menyebut toko tertentu.
_GENERIC_NAME_TOKENS: FrozenSet[str] = frozenset({
    'coffee', 'cafe', 'kafe', 'kopi', 'toko', 'kedai', 'warung', 'space', 'kitchen',
    'and', 'dan', 'di', 'the', 'co', 'pontianak', 'resto', 'bar', 'house', 'shop',
    'select', 'roastery', 'eatery', 'bistro', 'tea',
})

# Bagian alamat yang terlalu umum untuk dijadikan penanda lokasi.
_GENERIC_ADDRESS_TOKENS: FrozenSet[str] = frozenset({
    'kota', 'pontianak', 'kalimantan', 'barat', 'indonesia', 'kec', 'sel', 'no', 'rw',
    'rt', 'blok', 'jl', 'jln', 'komp', 'darat', 'sungai', 'parit', 'kab', 'kubu', 'raya',
})

# Varian ejaan fasilitas yang belum ada di review_keywords pill (khusus deteksi intent).
FACILITY_ALIASES: Dict[str, Tuple[str, ...]] = {
    'musholla': ('musala', 'mushola', 'musholah', 'mushala', 'solat', 'shalat', 'tempat ibadah'),
    'ruangan_dingin': ('dingin', 'ber ac', 'full ac', 'indoor ac'),
    'parkir_luas': ('parkiran', 'tempat parkir', 'parkir mobil', 'parkir motor'),
    'banyak_colokan_terminal': ('stopkontak', 'colokan', 'cas hp', 'charge'),
    'wifi_kencang': ('wi fi', 'internet cepat', 'sinyal'),
    'toilet_bersih': ('kamar kecil',),
    'smoking_area': ('ngerokok', 'ngudud', 'vape'),
    'area_outdoor': ('luar ruangan', 'taman', 'teras'),
    'makanan_berat': ('makan berat', 'makan siang', 'makan malam', 'menu makanan'),
    'ramah_hewan': ('pet friendly', 'hewan peliharaan'),
    'akses_kursi_roda': ('difabel', 'ramp'),
}

_HOURS_RE = re.compile(
    r'\b(24\s*jam|24/7|nonstop|non\s*stop|buka\s+(sampai|hingga|jam|pagi|subuh|malam)|'
    r'jam\s+\d{1,2}|sampai\s+(malam|pagi|subuh)|tengah\s+malam|dini\s+hari)\b'
)

_TOKEN_RE = re.compile(r'[a-z0-9]+')


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


def query_intent_routing_enabled() -> bool:
    return _env_flag('COFIND_QUERY_INTENT_ROUTING', True)


def intent_min_candidates(limit: Optional[int] = None) -> int:
    raw = (os.getenv('COFIND_INTENT_MIN_CANDIDATES') or '').strip()
    try:
        value = int(raw) if raw else 3
    except ValueError:
        value = 3
    value = max(1, min(50, value))
    if limit is not None:
        value = min(value, max(1, int(limit)))
    return value


def normalize_mode(value: Optional[str]) -> str:
    raw = str(value or '').strip().lower()
    aliases = {
        'bm25': MODE_SPARSE, 'sparse_only': MODE_SPARSE, 'lexical': MODE_SPARSE,
        'dense_only': MODE_DENSE, 'semantic': MODE_DENSE, 'vector': MODE_DENSE,
        'hybrid_rrf': MODE_HYBRID, 'rrf': MODE_HYBRID,
    }
    raw = aliases.get(raw, raw)
    return raw if raw in VALID_MODES else MODE_HYBRID


@dataclass(frozen=True)
class RetrievalStrategy:
    mode: str
    reason: str
    confidence: float
    signals: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, object]:
        return {
            'mode': self.mode,
            'reason': self.reason,
            'confidence': round(float(self.confidence), 2),
            'signals': dict(self.signals),
        }


# --------------------------------------------------------------------------
# Deteksi sinyal
# --------------------------------------------------------------------------


def _norm(text: str) -> str:
    base = str(text or '').lower()
    try:
        slang = normalize_text_with_slang(base)
    except Exception:  # pragma: no cover - normalisasi slang opsional
        slang = base
    # Simpan bentuk asli dan bentuk slang-normal supaya "colokan" & "stopkontak" sama-sama cocok.
    return f' {" ".join(_TOKEN_RE.findall(base))} | {" ".join(_TOKEN_RE.findall(slang))} '


def _phrase_in(haystack: str, phrase: str) -> bool:
    words = _TOKEN_RE.findall(str(phrase or '').lower())
    if not words:
        return False
    return f' {" ".join(words)} ' in haystack


def _facility_lexicon() -> Dict[str, Tuple[str, ...]]:
    from pill_config import FACILITY_ATTRIBUTE_PILLS, PILL_MAPPING

    out: Dict[str, Tuple[str, ...]] = {}
    for key in FACILITY_ATTRIBUTE_PILLS:
        if key in AMBIENCE_PILLS:
            continue
        words = [str(w) for w in (PILL_MAPPING.get(key) or {}).get('review_keywords') or []]
        # Kata "adem" ambigu (suhu vs suasana); biarkan dideteksi sebagai vibe.
        words = [w for w in words if w.strip().lower() not in VIBE_TERMS]
        words.extend(FACILITY_ALIASES.get(key, ()))
        label = str((PILL_MAPPING.get(key) or {}).get('label') or '').strip()
        if label and label.lower() not in VIBE_TERMS:
            words.append(label)
        out[key] = tuple(words)
    return out


def _activity_pill_keys() -> FrozenSet[str]:
    from pill_config import FACILITY_ATTRIBUTE_PILLS, PILL_MAPPING

    return frozenset(k for k in PILL_MAPPING if k not in FACILITY_ATTRIBUTE_PILLS)


def _activity_lexicon() -> Dict[str, Tuple[str, ...]]:
    from pill_config import PILL_MAPPING

    out: Dict[str, Tuple[str, ...]] = {}
    for key in _activity_pill_keys():
        words = list((PILL_MAPPING.get(key) or {}).get('review_keywords') or [])
        label = str((PILL_MAPPING.get(key) or {}).get('label') or '')
        words.extend(w for w in re.split(r'[/,]', label) if w.strip())
        words.append(key)
        out[key] = tuple(str(w) for w in words if str(w).strip())
    return out


def _name_core(name: str) -> str:
    base = str(name or '').split(' - ')[0]
    tokens = [t for t in _TOKEN_RE.findall(base.lower()) if t not in _GENERIC_NAME_TOKENS]
    return ' '.join(tokens)


def _street_names(address: str) -> List[str]:
    out: List[str] = []
    for part in str(address or '').split(','):
        part = re.sub(r'\bno\.?\s*\S+.*$', '', part, flags=re.IGNORECASE)
        part = re.sub(r'^\s*(jl|jln|jalan|komp|kec)\.?\s*', '', part.strip(), flags=re.IGNORECASE)
        tokens = [t for t in _TOKEN_RE.findall(part.lower()) if t not in _GENERIC_ADDRESS_TOKENS]
        tokens = [t for t in tokens if not t.isdigit()]
        phrase = ' '.join(tokens)
        if len(phrase) >= 4:
            out.append(phrase)
        # Token tunggal yang cukup khas (mis. "perdana" dari "Perdana Square").
        out.extend(t for t in tokens if len(t) >= 5 and t != phrase)
    return out


def _gazetteer(profiles: Optional[Iterable[dict]]) -> Tuple[Dict[str, str], Tuple[str, ...]]:
    """(nama inti toko → nama asli, frasa lokasi dari alamat)."""
    names: Dict[str, str] = {}
    places: List[str] = []
    for profile in profiles or []:
        name = str((profile or {}).get('name') or '').strip()
        core = _name_core(name)
        if len(core) >= 3:
            names.setdefault(core, name)
        places.extend(_street_names(str((profile or {}).get('address') or '')))
    return names, tuple(dict.fromkeys(places))


def _hits(haystack: str, lexicon: Dict[str, Tuple[str, ...]]) -> List[str]:
    return sorted(key for key, words in lexicon.items() if any(_phrase_in(haystack, w) for w in words))


# --------------------------------------------------------------------------
# Klasifikasi
# --------------------------------------------------------------------------


def classify_retrieval_strategy(
    *,
    query_text: str = '',
    pills: Sequence[str] = (),
    activity_pills: Sequence[str] = (),
    attribute_pills: Sequence[str] = (),
    sparse_tokens: Optional[Sequence[str]] = None,
    orchestration_patterns: Sequence[str] = (),
    profiles: Optional[Iterable[dict]] = None,
) -> RetrievalStrategy:
    """
    Pilih strategi penelusuran untuk satu kueri.

    - Jalur pill: ``activity_pills`` / ``attribute_pills`` dari UI.
    - Jalur teks bebas: ``query_text`` + ``sparse_tokens`` (keyword final untuk BM25)
      + ``orchestration_patterns`` dari ``query_orchestrator``.
    - ``profiles`` dipakai untuk mengenali nama toko & lokasi nyata dari alamat toko.
    """
    if not query_intent_routing_enabled():
        return RetrievalStrategy(MODE_HYBRID, 'routing_disabled', 1.0, {'routing': False})

    activity_set = set(activity_pills or ())
    attribute_set = set(attribute_pills or ())
    if pills and not (activity_set or attribute_set):
        acts = _activity_pill_keys()
        for p in pills:
            (activity_set if p in acts else attribute_set).add(p)

    text = str(query_text or '').strip()
    hay = _norm(text) if text else ''

    facility_hits = sorted(attribute_set - AMBIENCE_PILLS)
    ambience_hits = sorted(attribute_set & AMBIENCE_PILLS)
    activity_hits = sorted(activity_set)
    vibe_terms: List[str] = []
    shop_hits: List[str] = []
    place_hits: List[str] = []
    hours_hit = False

    if hay:
        facility_hits = sorted(set(facility_hits) | set(_hits(hay, _facility_lexicon())))
        activity_hits = sorted(set(activity_hits) | set(_hits(hay, _activity_lexicon())))
        vibe_terms = [w for w in VIBE_TERMS if _phrase_in(hay, w)]
        hours_hit = bool(_HOURS_RE.search(hay))
        names, places = _gazetteer(profiles)
        shop_hits = sorted({orig for core, orig in names.items() if _phrase_in(hay, core)})
        place_hits = sorted({p for p in places if _phrase_in(hay, p)})
        place_hits += [m for m in PLACE_MARKERS if _phrase_in(hay, m)]

    patterns = [str(p) for p in (orchestration_patterns or ())]
    vibe_pattern = any(p in ('vibe_subjective', 'persona_activity') for p in patterns)

    rigid = bool(facility_hits) or hours_hit
    real_place = bool(shop_hits) or bool(place_hits)
    vibe = bool(vibe_terms) or bool(ambience_hits) or vibe_pattern
    activity = bool(activity_hits)

    tokens = [str(t).strip() for t in (sparse_tokens or []) if str(t or '').strip()]
    has_lexical_anchor = bool(tokens) if sparse_tokens is not None else True

    signals: Dict[str, object] = {
        'facility': facility_hits,
        'hours': hours_hit,
        'shop_names': shop_hits,
        'places': place_hits,
        'vibe_terms': vibe_terms,
        'ambience_pills': ambience_hits,
        'activity': activity_hits,
        'orchestration_patterns': patterns,
        'sparse_tokens': len(tokens) if sparse_tokens is not None else None,
    }

    if real_place and (vibe or activity):
        return RetrievalStrategy(MODE_HYBRID, 'real_place_with_vibe', 0.9, signals)
    if (rigid or real_place) and not (vibe or activity):
        reason = 'exact_place' if real_place and not rigid else 'exact_attribute'
        if real_place and rigid:
            reason = 'exact_place_and_attribute'
        return RetrievalStrategy(MODE_SPARSE, reason, 0.85, signals)
    if not has_lexical_anchor and not (rigid or real_place):
        return RetrievalStrategy(MODE_DENSE, 'no_lexical_anchor', 0.7, signals)
    if rigid and (vibe or activity):
        return RetrievalStrategy(MODE_HYBRID, 'attribute_with_vibe', 0.8, signals)
    if vibe or activity:
        return RetrievalStrategy(MODE_HYBRID, 'vibe_or_activity', 0.75, signals)
    return RetrievalStrategy(MODE_HYBRID, 'ambiguous_default', 0.5, signals)
