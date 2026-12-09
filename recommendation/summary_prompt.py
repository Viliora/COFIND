"""Prompt ringkasan LLM per toko (blok data, syarat keluaran, pesan sistem)."""

from __future__ import annotations

from generation.coverage import supplemental_coverage_lines
from generation.grounding import format_activity_context_block
from generation.llm import get_llm_run_route
from preprocessing.normalize import tokenize_normalized
from preprocessing.review_text import shop_match_corpus_text
from query.pills import PILL_LABELS, PILL_MAPPING
from recommendation.config import (
    COFIND_SUMMARY_GEMINI_MAX_TOKENS,
    COFIND_SUMMARY_MAX_TOKENS,
    COFIND_SUMMARY_MIN_CHARS,
    COFIND_SUMMARY_MIN_SENTENCES,
)
from recommendation.llm_io import (
    _llm_model_id,
)
from recommendation.quotes import (
    _collect_modal_quote_groups,
    _quote_has_activity_or_semantic_link,
    _relevant_quote_lines_for_prompt,
)
from recommendation.text import (
    _compact_prompt_block,
    _normalize_keyword_phrase,
    _normalize_whitespace,
    _plain_pill_label,
    _quote_too_short,
    _split_preference_pills,
)
from retrieval.hybrid import text_matches_tokens

_GENERIC_PRAISE_MARKERS = (
    'kopi enak',
    'kopinya enak',
    'makanan enak',
    'makanannya enak',
    'pelayanan ramah',
    'pelayanannya ramah',
    'recommended',
    'worth it',
    'tempatnya nyaman',
    'tempat nyaman',
    'enak banget',
    'recommended banget',
    'rasanya enak',
    'menu enak',
)

_FREE_TEXT_GENERIC_STOP = frozenset(
    {
        'coffee',
        'shop',
        'kafe',
        'cafe',
        'tempat',
        'kedai',
    }
)


def _looks_like_generic_praise(text):
    normalized = _normalize_keyword_phrase(text)
    if not normalized or len(normalized) > 90:
        return False
    return any(marker in normalized for marker in _GENERIC_PRAISE_MARKERS)


def _filter_generic_unrelated_quotes(quotes, pills, search_keywords=None):
    """Buang pujian generik tanpa kaitan aktivitas; jangan sampai kehabisan bukti."""
    rows = [row for row in (quotes or []) if isinstance(row, dict)]
    if not rows:
        return list(quotes or [])
    kept = []
    for row in rows:
        if _quote_has_activity_or_semantic_link(row, pills, search_keywords):
            kept.append(row)
            continue
        if _looks_like_generic_praise(row.get('quote') or ''):
            continue
        kept.append(row)
    return kept if kept else list(rows)


def _free_text_uncovered_keywords(shop, keywords, *, limit=6):
    """
    Keyword free text yang TIDAK ditemukan buktinya di korpus ulasan toko ini.

    Dipakai untuk jalur free text tanpa pill match (RRF), di mana tidak ada
    `covered_pills`/`uncovered_pills` (keduanya kosong karena `pills=[]`).
    Pencocokan memakai `text_matches_tokens` yang sama dengan hybrid retrieval,
    jadi konsisten dengan definisi "ada bukti" di tempat lain pipeline.
    """
    cleaned = []
    seen = set()
    for kw in keywords or []:
        text = str(kw or '').strip()
        key = text.lower()
        if not text or key in seen or key in _FREE_TEXT_GENERIC_STOP:
            continue
        seen.add(key)
        cleaned.append(text)
    if not cleaned:
        return [], []

    reviews = (shop.get('profile') or {}).get('reviews') or []
    corpus = shop_match_corpus_text(reviews)
    covered, uncovered = [], []
    for kw in cleaned:
        # Normalisasi slang/sinonim domain (sama seperti BM25/dense query) sebelum
        # dicocokkan — tanpa ini "wfc"/"colokan" tidak match korpus yang sudah
        # ternormalisasi jadi "work from cafe"/"stopkontak".
        kw_tokens = tokenize_normalized(kw) or [kw]
        if corpus and text_matches_tokens(corpus, kw_tokens):
            covered.append(kw)
        else:
            uncovered.append(kw)
    return covered, uncovered[:limit]


def _user_need_coverage_prompt_lines(shop, pills, search_keywords):
    """
    Baris injeksi konteks untuk Step 5: kebutuhan user mana yang terbukti vs belum
    di ulasan toko ini (pill path atau free-text keywords).

    Bila `need_evidence` (bukti semantik per need) sudah dihitung, blok leksikal ini
    tidak dipakai: cakupan leksikal bisa salah (mis. "musala" vs "musholla").
    """
    if (shop.get('evidence') or {}).get('need_evidence'):
        return []
    detail = shop.get('score_detail') or {}
    lines = []
    if pills:
        covered_labels = [
            _plain_pill_label(PILL_LABELS.get(p, p)) for p in (detail.get('covered_pills') or [])
        ]
        uncovered_labels = [
            _plain_pill_label(PILL_LABELS.get(p, p)) for p in (detail.get('uncovered_pills') or [])
        ]
        if covered_labels:
            lines.append(
                'Kebutuhan user yang TERBUKTI di ulasan toko ini: ' + ', '.join(covered_labels)
            )
        if uncovered_labels:
            lines.append(
                'Kebutuhan user yang BELUM terbukti di ulasan toko ini: '
                + ', '.join(uncovered_labels)
            )
    else:
        covered_kw, uncovered_kw = _free_text_uncovered_keywords(shop, search_keywords)
        if covered_kw:
            lines.append(
                'Kata kunci kebutuhan user yang TERBUKTI di ulasan toko ini: '
                + ', '.join(covered_kw)
            )
        if uncovered_kw:
            lines.append(
                'Kata kunci kebutuhan user yang BELUM terbukti di ulasan toko ini: '
                + ', '.join(uncovered_kw)
            )
    return lines


def _shop_summary_data_block(shop, pills, search_keywords, *, prefer_gemini=False):
    """
    Blok data SATU toko untuk prompt ringkasan.

    Bila `need_evidence` tersedia (bukti semantik per kebutuhan user), blok data HANYA berisi
    klausa ber-ID per kebutuhan (termasuk klausa KELUHAN) dan sinyal profil. Kutipan umum
    yang dipilih token retrieval tidak lagi dikirim: token retrieval hanya untuk menjaring
    kandidat, sehingga LLM tidak membahas hal yang tidak diminta (mis. wifi dari hint pill).
    """
    from generation.need_evidence import need_prompt_block

    evidence = shop.get('evidence') or {}
    need_evidence = evidence.get('need_evidence') or []
    supporting_quotes = []
    quote_limit = 0
    if not need_evidence:
        supporting_quotes, _caveat_quotes = _collect_modal_quote_groups(
            evidence,
            pills,
            search_keywords=search_keywords,
        )
        if not evidence.get('llm_extracted'):
            supporting_quotes = _filter_generic_unrelated_quotes(
                supporting_quotes,
                pills,
                search_keywords,
            )
        quote_limit = 5 if prefer_gemini else 4
    quote_char_limit = 260 if prefer_gemini else 220
    supplement = supplemental_coverage_lines(shop, pills)
    # Catat konteks yang dilihat LLM: konteks cek sitasi / Claim Verifier + retrieved_contexts RAGAS.
    if isinstance(shop.get('evidence'), dict):
        context_texts = [
            _normalize_whitespace(str((row or {}).get('quote') or (row or {}).get('text') or ''))
            for row in supporting_quotes[:quote_limit]
            if isinstance(row, dict)
        ]
        for entry in need_evidence:
            for cand in entry.get('candidates') or []:
                context_texts.append(_normalize_whitespace(str(cand.get('clause') or '')))
        seen_ctx = set()
        context_rows = []
        for text in context_texts:
            key = text.lower()
            if not text or key in seen_ctx or (not need_evidence and _quote_too_short(text)):
                continue
            seen_ctx.add(key)
            context_rows.append({'quote': text})
        shop['evidence']['summary_context_quotes'] = context_rows
        shop['evidence']['summary_profile_lines'] = list(supplement or [])

    shop_name = shop.get('name') or 'Coffee shop ini'
    lines = [f'Tempat: {shop_name}']
    if pills and not need_evidence:
        detail = shop.get('score_detail') or {}
        covered = set(detail.get('covered_pills') or [])
        covered_activity = [
            _plain_pill_label(PILL_LABELS.get(p, p))
            for p in (detail.get('activity_pills') or [])
            if p in covered
        ]
        covered_attrs = [
            _plain_pill_label(PILL_LABELS.get(p, p))
            for p in (detail.get('attribute_pills') or [])
            if p in covered
        ]
        if covered_activity:
            lines.append(f'Aktivitas yang ADA bukti ulasannya: {", ".join(covered_activity)}')
        if covered_attrs:
            lines.append(
                f'Fasilitas tambahan yang ADA buktinya (ulasan/profil/jam buka): {", ".join(covered_attrs)}'
            )
    if supplement:
        lines.append('Sinyal pendukung (profil/jam buka):\n' + '\n'.join(supplement))

    if need_evidence:
        lines.append(
            'Bukti per kebutuhan user (klausa ulasan ber-ID, dipilih berdasarkan MAKNA; '
            'KELUHAN = ulasan negatif soal kebutuhan itu):\n' + need_prompt_block(need_evidence)
        )
    else:
        relevant_quote_lines = _relevant_quote_lines_for_prompt(
            {'modal_display_quotes': supporting_quotes[:quote_limit]},
            limit=quote_limit,
            char_limit=quote_char_limit,
        ) or ['- (tidak ada kutipan yang cocok konteks)']
        need_coverage_lines = _user_need_coverage_prompt_lines(shop, pills, search_keywords)
        if need_coverage_lines:
            lines.append(
                'Cakupan kebutuhan user vs ulasan toko (WAJIB dibahas):\n'
                + '\n'.join(f'- {line}' for line in need_coverage_lines)
            )
        lines.append('Kutipan relevan (bukti utama):\n' + '\n'.join(relevant_quote_lines))
    return '\n'.join(lines)


def _summary_use_gemini(summary_route_mode=None):
    """True jika Step 5 memakai Gemini sebagai provider utama."""
    if summary_route_mode == 'gemini':
        return True
    if summary_route_mode in ('hf', 'off'):
        return False
    route = get_llm_run_route()
    if route is not None:
        return route.mode != 'hf'
    return True


def _summary_output_requirements_block(*, strict=False):
    min_chars = COFIND_SUMMARY_MIN_CHARS
    lines = [
        'Persyaratan panjang & kualitas:',
        f'- Paragraf (field "paragraph", atau gabungan "sentences") 3-5 kalimat utuh, '
        f'minimal ±{min_chars} karakter. Prioritaskan '
        'kalimat yang selesai rapi di atas menambah detail baru.',
        '- Bahasa Indonesia sehari-hari yang hangat seperti rekomendasi dari teman, bukan '
        'laporan formal (hindari "berdasarkan hasil analisis", "secara eksplisit"); jangan '
        'menyalin label data (ID, "didukung", "KELUHAN") ke dalam paragraf.',
        '- DILARANG kalimat generik seperti "X dinilai cocok" atau hanya menyebut nama toko '
        'tanpa detail ulasan.',
        '- Jujur soal jumlah bukti: bila suatu kebutuhan hanya didukung 1 ulasan, tulis '
        '"satu pengunjung menyebut..." dan JANGAN pakai kata generalisasi ("umumnya", '
        '"banyak pengunjung", "kebanyakan", "selalu"). Kata generalisasi hanya boleh bila '
        'data menyebut setidaknya 2 ulasan untuk kebutuhan itu.',
        '- WAJIB akhiri paragraf dengan tanda baca (. ! atau ?).',
    ]
    if strict:
        lines.append(
            '- Respons sebelumnya ditolak (terlalu pendek/generik/terpotong). Tulis ulang '
            'paragraf yang ringkas tapi TUNTAS, tetap berbasis data.'
        )
    return '\n'.join(lines)


def _single_shop_summary_prompt(
    shop,
    pills,
    search_keywords,
    intent_line,
    *,
    quality_boost=False,
    prefer_gemini=False,
    summary_framing=None,
):
    """Prompt satu toko: verdict per kebutuhan + satu paragraf jujur berbasis klausa ulasan."""
    shop_name = shop.get('name') or 'Coffee shop ini'
    need_evidence = (shop.get('evidence') or {}).get('need_evidence') or []
    data_block = _compact_prompt_block(
        _shop_summary_data_block(
            shop,
            pills,
            search_keywords,
            prefer_gemini=prefer_gemini,
        ),
        3400 if need_evidence else 2400,
    )
    activity_pills, _ = _split_preference_pills(pills)
    activity_context = format_activity_context_block(
        activity_pills,
        pill_mapping=PILL_MAPPING,
        pill_labels=PILL_LABELS,
    )
    context_section = f'{activity_context}\n\n' if activity_context else ''
    framing_block = ''
    if summary_framing:
        framing_block = f'Catatan framing (WAJIB diikuti):\n{summary_framing}\n\n'

    style_rules = (
        'Aturan gaya:\n'
        '- Netral dan berbasis ulasan; hindari kata sifat emosional ekstrem dan jangan '
        'menyerang pemilik/staf secara personal.\n'
        "- Sudut pandang orang ketiga; JANGAN menyalin kata 'saya'/'aku'/'kami' dari ulasan.\n"
        '- Kalimat pertama langsung menjawab kebutuhan user dan alasan utama toko ini '
        'direkomendasikan (sebut nama toko).\n'
        '- Jangan menambah fakta (harga, jam buka, fasilitas) yang tidak ada di data.\n'
    )
    if need_evidence:
        need_ids = ', '.join(str(e['need_id']) for e in need_evidence)
        task = (
            f'Langkah 1 — nilai SETIAP kebutuhan ({need_ids}) dari klausa ber-ID di data:\n'
            '- "didukung": ada klausa positif yang benar-benar membahas kebutuhan itu;\n'
            '- "dikeluhkan": klausa yang relevan justru mengeluhkan atau menyatakan tidak ada;\n'
            '- "campuran": ada klausa positif dan ada keluhan;\n'
            '- "tidak_dibahas": tidak ada klausa yang benar-benar membahas kebutuhan itu.\n'
            'Klausa dipilih mesin berdasarkan kemiripan MAKNA, jadi ejaan/kata bisa berbeda dari '
            'kata user (mis. "mushola" sama dengan "musala", "sunyi" sama dengan "tidak ribut"). '
            'Abaikan klausa yang tidak nyambung dengan kebutuhannya.\n\n'
            'Langkah 2 — tulis paragraf sebagai daftar kalimat bersitasi ("sentences"):\n'
            '- WAJIB menyinggung SEMUA kebutuhan sesuai verdict-nya (boleh digabung dalam satu '
            'kalimat), dengan detail konkret dari klausanya.\n'
            '- SETIAP kalimat wajib mencantumkan ID klausa yang mendasarinya di "evidence" dan '
            'ID kebutuhan yang dibahas di "need". Isi kalimat hanya boleh berasal dari klausa '
            'yang dirujuk; kalimat tanpa klausa pendukung akan dibuang sistem.\n'
            '- Dikeluhkan/campuran: sampaikan jujur apa keluhannya, jangan diperhalus jadi pujian.\n'
            '- Tidak dibahas: tulis kalimat terus terang bahwa belum ada ulasan yang membahasnya '
            '("evidence": [], "need": [id kebutuhan itu]); jangan menyimpulkan fasilitas itu '
            'tidak ada.\n'
            '- Jangan menambah saran atau fakta di luar klausa (jam datang, harga, menu, dll.).\n'
        )
        output_line = (
            'Balas HANYA dengan JSON murni: '
            '{"needs":[{"id":"n1","verdict":"didukung|dikeluhkan|campuran|tidak_dibahas",'
            '"evidence":["c1"]}],"sentences":[{"text":"...","evidence":["c1"],"need":["n1"]}]}'
        )
    else:
        task = (
            'Tulis satu paragraf: jawab kebutuhan user, beri 1-2 detail konkret dari kutipan, dan '
            'bila ada kebutuhan user yang belum ada buktinya di blok cakupan, sebutkan terus terang '
            'secara natural (jangan menyimpulkan fasilitasnya tidak ada).\n'
        )
        output_line = 'Balas HANYA dengan JSON murni: {"paragraph":"..."}'
    return (
        f'Tulis rekomendasi untuk {shop_name} berdasarkan ulasan pelanggan — gaya rekomendasi '
        'dari teman, bukan laporan formal.\n\n'
        f'Kebutuhan user: {intent_line}.\n\n'
        f'{framing_block}'
        f'{context_section}'
        f'{data_block}\n\n'
        f'{task}\n'
        f'{style_rules}\n'
        f'{_summary_output_requirements_block(strict=False)}\n\n'
        f'{output_line}'
    )


def _step5_summary_system_message(*, strict_json=False, for_gemini=False):
    base = (
        'Anda menulis rekomendasi SATU coffee shop dari ulasan pelanggan untuk modal rekomendasi, '
        'dengan gaya santai dari teman — bukan laporan formal/baku. '
        'Sudut pandang orang ketiga; jangan menyalin kata saya/aku/kami. '
        'Pahami MAKSUD kebutuhan user, bukan kecocokan kata persis. '
        'Setiap kebutuhan user wajib dibahas jujur: didukung, dikeluhkan, campuran, atau belum '
        'dibahas ulasan. Hanya fakta dari data; paragraf wajib diakhiri tanda baca. '
    )
    if for_gemini or strict_json:
        base += (
            f'Paragraf WAJIB minimal {COFIND_SUMMARY_MIN_SENTENCES} kalimat '
            f'dan sekitar {COFIND_SUMMARY_MIN_CHARS}+ karakter, Bahasa Indonesia. '
            'Tanpa markdown, tanpa code fence, tanpa teks di luar JSON. '
        )
    if strict_json:
        base += 'Respons sebelumnya ditolak — perbaiki sekarang. '
    base += 'Jawab hanya JSON sesuai format yang diminta.'
    return base


def _summary_llm_call_kwargs(
    *,
    strict_json=False,
    quality_boost=False,
    prefer_gemini=False,
):
    use_gemini = prefer_gemini or quality_boost or _summary_use_gemini(None)
    max_tokens = COFIND_SUMMARY_GEMINI_MAX_TOKENS if use_gemini else COFIND_SUMMARY_MAX_TOKENS
    temperature = 0.1 if (strict_json or use_gemini) else 0.2
    kwargs = {
        'max_tokens': max_tokens,
        'temperature': temperature,
        'usage_stage': 'summary_retry' if strict_json else 'summary',
    }
    if use_gemini:
        kwargs['model'] = None
        kwargs['prefer_provider'] = 'gemini'
    else:
        kwargs['model'] = _llm_model_id()
        kwargs['prefer_provider'] = None
    return kwargs


def _summary_user_prompt_for_shop(
    shop,
    pills,
    search_keywords,
    intent_line,
    *,
    prefer_gemini,
    reject_reason=None,
    summary_framing=None,
):
    """User prompt Step 5. Catatan "ditolak" hanya ditambahkan saat retry."""
    prompt = _single_shop_summary_prompt(
        shop,
        pills,
        search_keywords,
        intent_line,
        quality_boost=prefer_gemini,
        prefer_gemini=prefer_gemini,
        summary_framing=summary_framing,
    )
    if reject_reason:
        prompt += (
            f'\n\nRespons sebelumnya ditolak: {reject_reason}.\n'
            f'{_summary_output_requirements_block(strict=True)}\n'
            'Tulis ulang JSON dengan paragraf lengkap.'
        )
    return prompt
