"""Kueri Places Text Search (New) per pill aktivitas (hanya place_id di output fetch)."""

from __future__ import annotations

from typing import Any

# Sesuai brief penelitian / UI; dipakai fetch_activity_place_ids.py (tanpa tulis DB).
ACTIVITY_TEXT_SEARCH_QUERIES: tuple[dict[str, Any], ...] = (
    {
        "key": "belajar",
        "label": "Belajar dan mengerjakan tugas",
        "text_query": (
            "coffee shop Pontianak tenang wifi colokan laptop belajar baca buku nugas "
            "skripsi tugas kuliah suasana kondusif meja kerja"
        ),
    },
    {
        "key": "kerja",
        "label": "WFC / kerja",
        # Text Search butuh istilah listing/maps (wifi, colokan), bukan hanya gaya ulasan.
        "text_query": (
            "coffee shop Pontianak wifi colokan laptop work from cafe kerja remote wfc"
        ),
    },
    {
        "key": "meeting_sosialisasi",
        "label": "Meeting / sosialisasi",
        "text_query": (
            "coffee shop Pontianak ruang meeting rapat meja besar pertemuan kelompok"
        ),
    },
    {
        "key": "keluarga",
        "label": "Family time",
        "text_query": (
            "cocok buat bawa keluarga dan anak kecil, ramah anak, ada kursi bayi, "
            "tersedia menu makanan dan minuman"
        ),
    },
    {
        "key": "instagrammable",
        "label": "Feeds hunter",
        "text_query": (
            "coffee shop Pontianak instagrammable aesthetic spot foto feed interior design "
            "unik trendy mewah estetik cantik"
        ),
    },
    {
        "key": "nongkrong_hangout",
        "label": "Nongkrong dan bersantai",
        "text_query": (
            "cocok nongkrong dan bersantai bareng teman, hangout lama ngobrol sambil ngopi"
        ),
    },
)


def activity_keys() -> list[str]:
    return [str(item["key"]) for item in ACTIVITY_TEXT_SEARCH_QUERIES]
