"""Kalibrasi ambang cosine similarity gerbang makna dengan contoh berlabel.

Label = apakah klausa MEMBAHAS aspek itu (topikal), bukan apakah nadanya positif.
Penilaian nada tetap tugas LLM di tahap berikutnya.
"""

try:  # dijalankan sebagai skrip
    import _bootstrap  # noqa: F401
except ModuleNotFoundError:  # dijalankan sebagai modul (python -m tests.smoke...)
    from tests.smoke import _bootstrap  # noqa: F401

from dotenv import load_dotenv

load_dotenv()

import numpy as np

import semantic_match as sm

ASPECTS = {
    'wifi_kencang': ['wifi kencang', 'wifi', 'wifi cepat', 'wifi lancar', 'internet cepat', 'koneksi stabil'],
    'musholla': ['ada musholla', 'musholla', 'tempat sholat', 'ruang sholat'],
    'ruangan_dingin': ['ruangan sejuk', 'ac', 'adem', 'sejuk', 'ruangan dingin'],
}

# (aspek, klausa, relevan_topikal)
CASES = [
    ('wifi_kencang', 'koneksinya ngebut', True),
    ('wifi_kencang', 'internetnya lancar jaya', True),
    ('wifi_kencang', 'jaringannya lelet sekali di jam sibuk', True),
    ('wifi_kencang', 'sinyal susah masuk di lantai dua', True),
    ('wifi_kencang', 'kopinya enak dan baristanya ramah', False),
    ('wifi_kencang', 'parkirannya sempit sekali', False),
    ('wifi_kencang', 'tempatnya instagramable banget', False),
    ('wifi_kencang', 'harganya masih masuk kantong mahasiswa', False),
    ('musholla', 'ada ruang sholat kecil di belakang', True),
    ('musholla', 'tempat ibadahnya bersih dan wangi', True),
    ('musholla', 'toiletnya lumayan bersih', False),
    ('musholla', 'menunya banyak pilihan', False),
    ('ruangan_dingin', 'di dalam adem banget', True),
    ('ruangan_dingin', 'ruangannya panas dan pengap', True),
    ('ruangan_dingin', 'kursinya empuk dan luas', False),
    ('ruangan_dingin', 'wifi lancar buat meeting online', False),

    # --- Tambahan 40 klausa: positif = membahas aspek (apa pun nadanya), negatif = topik lain ---
    # wifi_kencang: positif (7)
    ('wifi_kencang', 'wifinya kenceng banget buat zoom', True),
    ('wifi_kencang', 'koneksi internetnya stabil seharian', True),
    ('wifi_kencang', 'upload file besar tetap lancar di sini', True),
    ('wifi_kencang', 'sinyal wifi sering putus nyambung', True),
    ('wifi_kencang', 'speed internetnya lumayan cepat', True),
    ('wifi_kencang', 'password wifinya gampang dan langsung connect', True),
    ('wifi_kencang', 'wifinya lemot kalau lagi ramai', True),
    # wifi_kencang: negatif (7, termasuk fasilitas kerja yang berdekatan)
    ('wifi_kencang', 'colokan listriknya banyak di tiap meja', False),
    ('wifi_kencang', 'tempatnya sepi cocok buat ngerjain tugas', False),
    ('wifi_kencang', 'kopi susunya manis pas', False),
    ('wifi_kencang', 'baristanya cepat melayani pesanan', False),
    ('wifi_kencang', 'meja kerjanya luas dan kursinya nyaman', False),
    ('wifi_kencang', 'lokasinya gampang dicari dekat kampus', False),
    ('wifi_kencang', 'musik yang diputar enak didengar', False),
    # musholla: positif (7)
    ('musholla', 'musholla nya bersih dan nyaman buat sholat', True),
    ('musholla', 'tersedia mukena dan sajadah di dalam', True),
    ('musholla', 'tempat wudhunya lumayan luas', True),
    ('musholla', 'mushollanya sempit cuma muat dua orang', True),
    ('musholla', 'ada mushola di lantai atas', True),
    ('musholla', 'waktu adzan bisa sholat dengan tenang di sini', True),
    ('musholla', 'mushollanya kotor dan kurang terawat', True),
    # musholla: negatif (7, termasuk fasilitas yang berdekatan)
    ('musholla', 'toiletnya bersih dan wangi', False),
    ('musholla', 'parkiran motornya luas', False),
    ('musholla', 'wifinya kencang dan stabil', False),
    ('musholla', 'harga menunya terjangkau', False),
    ('musholla', 'tempatnya instagramable buat foto', False),
    ('musholla', 'pelayanannya ramah dan sopan', False),
    ('musholla', 'cocok buat nongkrong bareng teman', False),
    # ruangan_dingin: positif (6)
    ('ruangan_dingin', 'acnya dingin banget sampai menggigil', True),
    ('ruangan_dingin', 'ruangannya sejuk dan tidak gerah', True),
    ('ruangan_dingin', 'udara di dalam adem walaupun siang hari', True),
    ('ruangan_dingin', 'ac nya kurang dingin jadi agak gerah', True),
    ('ruangan_dingin', 'suhu ruangannya pas tidak kepanasan', True),
    ('ruangan_dingin', 'ruangan indoor nya panas karena acnya mati', True),
    # ruangan_dingin: negatif (6, termasuk hal fisik ruangan yang berdekatan)
    ('ruangan_dingin', 'lampunya terang cocok buat baca buku', False),
    ('ruangan_dingin', 'dekorasinya estetik dan unik', False),
    ('ruangan_dingin', 'area merokoknya terpisah dari ruangan utama', False),
    ('ruangan_dingin', 'suasananya ramai pas malam minggu', False),
    ('ruangan_dingin', 'mejanya bersih dan rapi', False),
    ('ruangan_dingin', 'menu makanannya banyak pilihan', False),
]

if not sm.model_available():
    raise SystemExit('model embedding tidak tersedia')

rows = []
for aspect, clause, expected in CASES:
    terms, matrix = sm.reference_embeddings(ASPECTS[aspect])
    vectors = sm.embed_texts([clause])
    vector = np.asarray(list(vectors.values())[0], dtype=np.float32).reshape(1, -1)
    scores = sm.similarity_matrix(vector, matrix).reshape(-1)
    best = int(np.argmax(scores))
    rows.append((aspect, clause, expected, float(scores[best]), terms[best]))

print(f"{'aspek':14} {'harusnya':9} {'skor':6} klausa -> frasa acuan terdekat")
for aspect, clause, expected, score, term in sorted(rows, key=lambda r: -r[3]):
    print(f"{aspect:14} {str(expected):9} {score:.3f}  {clause[:44]:46} -> {term}")

print('\nambang   presisi  recall  benar/total')
for threshold in (0.40, 0.55, 0.65, 0.70, 0.75, 0.78, 0.80, 0.81, 0.82, 0.83, 0.84, 0.85, 0.86, 0.88, 0.90):
    tp = sum(1 for a, c, e, s, t in rows if e and s >= threshold)
    fp = sum(1 for a, c, e, s, t in rows if not e and s >= threshold)
    fn = sum(1 for a, c, e, s, t in rows if e and s < threshold)
    tn = sum(1 for a, c, e, s, t in rows if not e and s < threshold)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    print(f"{threshold:.2f}     {precision:.2f}     {recall:.2f}    {tp + tn}/{len(rows)}")

sm.flush_cache()
