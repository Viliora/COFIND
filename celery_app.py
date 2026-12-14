from __future__ import annotations

import os
import ssl
import sys

# CLI `celery -A celery_app...` hanya menaruh folder kerja di sys.path selama modul ini
# di-import, lalu membuangnya. Impor lazy di dalam task (mis. `from retrieval...` di
# tasks.py) kemudian gagal dengan "No module named 'retrieval'". Taruh root repo secara
# permanen. Sengaja tanpa cek "sudah ada": saat modul ini di-import, entri sementara
# milik Celery (folder kerja = root repo) sudah ada dan nanti dihapus Celery; salinan
# kedua inilah yang tersisa.
_REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _REPO_ROOT)

from celery import Celery  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from core.redis_client import get_redis_url  # noqa: E402

load_dotenv(os.path.join(_REPO_ROOT, '.env'))


def _build_celery() -> Celery:
    redis_url = get_redis_url()
    app = Celery(
        'cofind',
        broker=redis_url,
        backend=redis_url,
        include=['tasks'],
    )

    conf = {
        'task_serializer': 'json',
        'result_serializer': 'json',
        'accept_content': ['json'],
        'timezone': 'Asia/Jakarta',
        'enable_utc': False,
        'task_track_started': True,
        'result_expires': int(os.getenv('COFIND_JOB_RESULT_TTL_SECONDS', '3600')),
        'worker_concurrency': int(os.getenv('CELERY_WORKER_CONCURRENCY', '1')),
        'worker_prefetch_multiplier': 1,
        'task_time_limit': int(os.getenv('COFIND_SUMMARY_TASK_TIME_LIMIT_SECONDS', '300')),
        'task_soft_time_limit': int(
            os.getenv('COFIND_SUMMARY_TASK_SOFT_TIME_LIMIT_SECONDS', '240')
        ),
        'broker_connection_retry_on_startup': True,
        # Batas tunggu koneksi saat mengantrekan dari request web; bila Redis tak menjawab,
        # schedule_review_embedding_after_write jatuh ke embedding sinkron.
        'broker_transport_options': {'socket_connect_timeout': 3},
    }

    # TLS untuk Upstash (rediss://)
    if redis_url.startswith('rediss://'):
        ssl_opts = {'ssl_cert_reqs': ssl.CERT_REQUIRED}
        conf['broker_use_ssl'] = ssl_opts
        conf['redis_backend_use_ssl'] = ssl_opts

    app.conf.update(conf)
    return app


celery_app = _build_celery()
