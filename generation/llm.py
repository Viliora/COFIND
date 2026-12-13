"""
Backend LLM: Google AI Studio Gemini (satu-satunya provider).

Lingkungan:
  GEMINI_API_KEY — API key dari AI Studio
  GEMINI_MODEL — default gemini-3.8-flash
  GEMINI_PROJECT_ID — opsional (logging / dokumentasi)
  COFIND_LLM_* — retries, backoff, batas token, temperature default
  COFIND_LLM_TIMEOUT_SECONDS — batas tunggu satu panggilan Gemini (default 45)

Jika panggilan Gemini gagal (quota, 429, dll.), exception diteruskan ke pemanggil
(yang memakai fallback deterministik); tidak ada provider LLM cadangan.
"""

from __future__ import annotations

import contextvars
import os
import re
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from time import time as monotonic_time
from typing import Dict, List, Literal, Optional, Tuple

from core.log import get_logger

logger = get_logger('llm')

GEMINI_API_KEY = (
    os.getenv('GEMINI_API_KEY') or os.getenv('GOOGLE_AI_STUDIO_API_KEY') or ''
).strip()
GEMINI_MODEL = (os.getenv('GEMINI_MODEL') or 'gemini-3.8-flash').strip()
GEMINI_PROJECT_ID = (os.getenv('GEMINI_PROJECT_ID') or '').strip()
_GEMINI_OPENAI_BASE = 'https://generativelanguage.googleapis.com/v1beta/openai/'

_MAX_CHAT_TOKENS_CAP = int(os.getenv('COFIND_LLM_MAX_CHAT_TOKENS_CAP', '900'))
_DEFAULT_TEMPERATURE = float(os.getenv('COFIND_LLM_DEFAULT_TEMPERATURE', '0.2'))
_DEFAULT_TOP_P = float(os.getenv('COFIND_LLM_DEFAULT_TOP_P', '0.9'))
_MAX_RETRIES = max(0, int(os.getenv('COFIND_LLM_MAX_RETRIES', '1')))
_BACKOFF_FACTOR = float(os.getenv('COFIND_LLM_BACKOFF_FACTOR', '0.8'))


def _timeout_seconds() -> float:
    try:
        value = float((os.getenv('COFIND_LLM_TIMEOUT_SECONDS') or '').strip() or 45)
    except ValueError:
        return 45.0
    return max(5.0, value)


# Tanpa batas, satu panggilan yang menggantung menahan thread gunicorn sampai worker di-timeout.
LLM_TIMEOUT_SECONDS = _timeout_seconds()
# Model Gemini "thinking" menghitung token penalaran ke max_tokens; 1024 sering habis
# sebelum JSON summary selesai (finish_reason=length, completion ~35 token).
GEMINI_SUMMARY_MAX_TOKENS = int(os.getenv('GEMINI_SUMMARY_MAX_TOKENS', '2048'))
# Berlaku untuk semua panggilan Gemini (intent, summary, Claim Verifier): tanpa ini
# token penalaran menghabiskan max_tokens dan JSON terpotong. Kosongkan untuk mematikan.
GEMINI_REASONING_EFFORT = (os.getenv('GEMINI_REASONING_EFFORT', 'low') or '').strip().lower()
_GEMINI_SUMMARY_STAGES = ('summary', 'summary_retry', 'summary_json_repair')
_gemini_reasoning_effort_unsupported = False

_last_llm_provider: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    'last_llm_provider',
    default=None,
)
_last_llm_model: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    'last_llm_model',
    default=None,
)
_last_finish_reason: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    'last_finish_reason',
    default=None,
)


class LlmRunRouteOfflineError(RuntimeError):
    """LLM sengaja dimatikan untuk run rekomendasi ini (probe gagal)."""


@dataclass(frozen=True)
class LlmRunRoute:
    mode: Literal['gemini', 'off']
    reason: str
    probed_at: float
    error_snippet: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


_llm_run_route: contextvars.ContextVar[Optional[LlmRunRoute]] = contextvars.ContextVar(
    'llm_run_route',
    default=None,
)


def _env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')


COFIND_LLM_PROBE_RECOMMEND = _env_flag('COFIND_LLM_PROBE_RECOMMEND', True)
# Hasil probe yang sukses dipakai ulang selama N detik (0 = probe di setiap run).
COFIND_LLM_PROBE_CACHE_SECONDS = float(os.getenv('COFIND_LLM_PROBE_CACHE_SECONDS', '120') or 0)

gemini_client = None

if GEMINI_API_KEY:
    try:
        from openai import OpenAI

        gemini_client = OpenAI(
            base_url=_GEMINI_OPENAI_BASE,
            api_key=GEMINI_API_KEY,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=0,  # retry diatur _call_with_retry, supaya hanya ada satu lapis
        )
        logger.info(
            f'LLM: Google AI Studio ({GEMINI_MODEL}'
            f'{", project=" + GEMINI_PROJECT_ID if GEMINI_PROJECT_ID else ""})'
        )
    except Exception as e:
        logger.warning(f'Gemini OpenAI client init gagal: {e}')
        gemini_client = None
else:
    logger.warning('GEMINI_API_KEY kosong — LLM nonaktif.')

LLM_BACKEND = 'gemini_openai' if gemini_client else 'none'


def _clamp_int(value: int, *, min_value: int, max_value: int) -> int:
    return max(min_value, min(max_value, int(value)))


def _normalize_temperature(value: float) -> float:
    return max(0.0, min(1.5, float(value)))


def _normalize_top_p(value: float) -> float:
    return max(0.1, min(1.0, float(value)))


_RETRYABLE_STATUS = frozenset({408, 429})
_RETRYABLE_ERROR_NAMES = frozenset({'APITimeoutError', 'APIConnectionError'})


def _is_retryable_error(err: Exception) -> bool:
    """True untuk kegagalan sementara: timeout/koneksi, 408, 429, dan 5xx.

    Error 4xx lain (mis. 400 permintaan salah, 401 kunci salah) tidak akan sembuh dengan
    diulang, jadi langsung diteruskan ke pemanggil.
    """
    code = _error_code(err)
    if code is not None:
        return code in _RETRYABLE_STATUS or code >= 500
    if isinstance(err, (TimeoutError, ConnectionError)):
        return True
    return any(cls.__name__ in _RETRYABLE_ERROR_NAMES for cls in type(err).__mro__)


def _call_with_retry(func, *args, **kwargs):
    last_err = None
    for attempt in range(_MAX_RETRIES + 1):
        try:
            return func(*args, **kwargs)
        except Exception as err:
            last_err = err
            if attempt >= _MAX_RETRIES or not _is_retryable_error(err):
                break
            sleep_s = max(0.0, _BACKOFF_FACTOR * (2**attempt))
            time.sleep(sleep_s)
    raise last_err  # type: ignore[misc]


def _error_code(err: Exception) -> Optional[int]:
    code = getattr(err, 'status_code', None)
    if isinstance(code, int):
        return code
    code = getattr(err, 'code', None)
    if isinstance(code, int):
        return code
    match = re.search(r'Error code:\s*(\d{3})', str(err))
    if match:
        return int(match.group(1))
    return None


def llm_is_available() -> bool:
    return gemini_client is not None


def begin_llm_run_route() -> contextvars.Token:
    return _llm_run_route.set(None)


def reset_llm_run_route(token: contextvars.Token) -> None:
    _llm_run_route.reset(token)


def get_llm_run_route() -> Optional[LlmRunRoute]:
    return _llm_run_route.get()


def set_llm_run_route(route: LlmRunRoute) -> None:
    _llm_run_route.set(route)


def _probe_provider_once(provider: str, model_id: str) -> Tuple[bool, Optional[str]]:
    """Satu chat minimal untuk cek kredit/akses provider."""
    messages = [{'role': 'user', 'content': '.'}]
    try:
        _create_chat_completion(
            provider=provider,
            model_id=model_id,
            messages=messages,
            max_tokens=1,
            temperature=0.0,
            top_p=0.9,
            usage_stage='llm_probe',
        )
        return True, None
    except Exception as err:
        return False, str(err)[:200]


def _probe_llm_uncached() -> LlmRunRoute:
    """Probe sekali; set context route untuk run rekomendasi."""
    now = monotonic_time()
    if gemini_client is None:
        route = LlmRunRoute(mode='off', reason='no_client_configured', probed_at=now)
    elif not COFIND_LLM_PROBE_RECOMMEND:
        route = LlmRunRoute(mode='gemini', reason='probe_disabled_config_only', probed_at=now)
    else:
        ok, err = _probe_provider_once('gemini', GEMINI_MODEL)
        if ok:
            route = LlmRunRoute(mode='gemini', reason='gemini_probe_ok', probed_at=now)
        else:
            route = LlmRunRoute(
                mode='off',
                reason='gemini_probe_failed',
                probed_at=now,
                error_snippet=err or 'gemini_probe_failed',
            )
    set_llm_run_route(route)
    return route


_probe_cache_lock = threading.Lock()
_probe_cache: Optional[LlmRunRoute] = None
_probe_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix='llm-probe')


def clear_llm_probe_cache() -> None:
    global _probe_cache
    with _probe_cache_lock:
        _probe_cache = None


def _cached_probe_route() -> Optional[LlmRunRoute]:
    ttl = COFIND_LLM_PROBE_CACHE_SECONDS
    if ttl <= 0:
        return None
    with _probe_cache_lock:
        cached = _probe_cache
    if cached is None or (monotonic_time() - cached.probed_at) > ttl:
        return None
    return cached


def probe_llm_for_recommendation_run(*, use_cache: bool = False) -> LlmRunRoute:
    """
    Probe route LLM untuk satu run rekomendasi dan set route di context saat ini.

    `use_cache=True` memakai ulang hasil probe yang sukses (mode gemini) selama
    `COFIND_LLM_PROBE_CACHE_SECONDS`, sehingga request berturut-turut tidak membayar satu
    panggilan LLM hanya untuk cek ketersediaan. Hasil `off` tidak pernah di-cache supaya
    pemulihan provider langsung terdeteksi.
    """
    if use_cache:
        cached = _cached_probe_route()
        if cached is not None:
            route = LlmRunRoute(
                mode=cached.mode,
                reason=f'{cached.reason}_cached',
                probed_at=cached.probed_at,
                error_snippet=cached.error_snippet,
            )
            set_llm_run_route(route)
            return route
    route = _probe_llm_uncached()
    if use_cache and COFIND_LLM_PROBE_CACHE_SECONDS > 0 and route.mode == 'gemini':
        global _probe_cache
        with _probe_cache_lock:
            _probe_cache = route
    return route


def start_llm_probe() -> 'Future[LlmRunRoute]':
    """Mulai probe di thread latar (dengan cache) agar jalan paralel dengan pemuatan data."""
    ctx = contextvars.copy_context()
    return _probe_executor.submit(ctx.run, probe_llm_for_recommendation_run, use_cache=True)


def finish_llm_probe(future: 'Future[LlmRunRoute]') -> LlmRunRoute:
    """Tunggu probe selesai dan set route-nya di context pemanggil."""
    route = future.result()
    set_llm_run_route(route)
    return route


def get_last_llm_provider() -> Tuple[Optional[str], Optional[str]]:
    """Provider dan model id dari panggilan chat terakhir di context request/thread ini."""
    return _last_llm_provider.get(), _last_llm_model.get()


def get_last_llm_finish_reason() -> Optional[str]:
    """finish_reason dari panggilan chat terakhir (stop, length, dll.)."""
    return _last_finish_reason.get()


def _record_last_llm_call(provider: str, model_id: str) -> None:
    _last_llm_provider.set(provider)
    _last_llm_model.set(model_id)


def _effective_max_tokens(
    max_tokens: int,
    *,
    provider: str,
    usage_stage: Optional[str],
) -> int:
    stage = str(usage_stage or '').strip().lower()
    if provider == 'gemini' and stage in _GEMINI_SUMMARY_STAGES:
        return _clamp_int(
            GEMINI_SUMMARY_MAX_TOKENS,
            min_value=max_tokens,
            max_value=max(32, _MAX_CHAT_TOKENS_CAP),
        )
    return max_tokens


def llm_provider_summary() -> Dict[str, object]:
    return {
        'backend': LLM_BACKEND,
        'gemini_configured': gemini_client is not None,
        'primary_provider': 'gemini' if gemini_client else None,
        'gemini_model': GEMINI_MODEL if gemini_client else None,
        'gemini_project_id': GEMINI_PROJECT_ID or None,
        'recommend_probe_enabled': COFIND_LLM_PROBE_RECOMMEND,
        'recommend_probe_hint': (
            'Run route (gemini|off) hanya di-set selama pipeline rekomendasi '
            'via probe_llm_for_recommendation_run(); GET status tidak mem-probe.'
        ),
    }


def finish_reason_from_chat_response(resp: object) -> Optional[str]:
    choices = getattr(resp, 'choices', None) or []
    if not choices:
        return None
    choice = choices[0]
    reason = getattr(choice, 'finish_reason', None) or getattr(choice, 'finishReason', None)
    return str(reason).strip() if reason else None


def usage_from_chat_response(resp: object) -> Optional[Dict[str, int]]:
    usage = getattr(resp, 'usage', None)
    if usage is None:
        return None
    prompt = int(getattr(usage, 'prompt_tokens', 0) or 0)
    completion = int(getattr(usage, 'completion_tokens', 0) or 0)
    total = int(getattr(usage, 'total_tokens', 0) or 0)
    if total <= 0:
        total = prompt + completion
    if prompt <= 0 and completion <= 0 and total <= 0:
        return None
    return {
        'prompt_tokens': prompt,
        'completion_tokens': completion,
        'total_tokens': total,
    }


def _create_chat_completion(
    *,
    provider: str,
    model_id: str,
    messages: List[Dict[str, str]],
    max_tokens: int,
    temperature: float,
    top_p: float,
    usage_stage: Optional[str] = None,
    response_format: Optional[Dict[str, object]] = None,
):
    client = gemini_client
    if client is None:
        raise RuntimeError(f'Client {provider} tidak terkonfigurasi')
    global _gemini_reasoning_effort_unsupported
    max_tokens = _effective_max_tokens(
        max_tokens,
        provider=provider,
        usage_stage=usage_stage,
    )
    call_kwargs = {
        'model': model_id,
        'messages': messages,
        'max_tokens': max_tokens,
        'temperature': temperature,
        'top_p': top_p,
    }
    if response_format is not None:
        call_kwargs['response_format'] = response_format
    if (
        provider == 'gemini'
        and GEMINI_REASONING_EFFORT
        and not _gemini_reasoning_effort_unsupported
    ):
        try:
            return _call_with_retry(
                client.chat.completions.create,
                reasoning_effort=GEMINI_REASONING_EFFORT,
                **call_kwargs,
            )
        except Exception as err:
            if _error_code(err) != 400:
                raise
            _gemini_reasoning_effort_unsupported = True
            logger.warning(
                f'Gemini menolak reasoning_effort={GEMINI_REASONING_EFFORT!r} '
                f'({str(err)[:160]}); lanjut tanpa parameter itu.'
            )
    return _call_with_retry(client.chat.completions.create, **call_kwargs)


def _chat(
    *,
    model: Optional[str],
    messages: List[Dict[str, str]],
    max_tokens: int,
    temperature: float,
    top_p: float,
    usage_stage: Optional[str],
    response_format: Optional[Dict[str, object]] = None,
) -> Tuple[str, Optional[Dict[str, int]], str]:
    """Return (content, usage, model_id_used)."""
    route = get_llm_run_route()
    if route is not None and route.mode == 'off':
        raise LlmRunRouteOfflineError(route.reason or 'llm_off')
    if gemini_client is None:
        raise RuntimeError('Tidak ada backend LLM (set GEMINI_API_KEY)')

    model_id = (model or GEMINI_MODEL).strip()
    resp = _create_chat_completion(
        provider='gemini',
        model_id=model_id,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
        top_p=top_p,
        usage_stage=usage_stage,
        response_format=response_format,
    )
    usage = usage_from_chat_response(resp)
    if usage is not None:
        try:
            from core.telemetry import push_llm_usage

            push_llm_usage(stage=usage_stage or 'llm_chat', model=model_id, **usage)
        except Exception:
            pass
    content = ((resp.choices or [{}])[0].message.content or '').strip()
    _last_finish_reason.set(finish_reason_from_chat_response(resp))
    _record_last_llm_call('gemini', model_id)
    return content, usage, model_id


def llm_chat_completions_create(
    *,
    model: Optional[str] = None,
    messages: List[Dict[str, str]],
    max_tokens: int = 512,
    min_tokens: int = 0,
    temperature: float = _DEFAULT_TEMPERATURE,
    top_p: float = _DEFAULT_TOP_P,
    usage_stage: Optional[str] = None,
    response_format: Optional[Dict[str, object]] = None,
) -> str:
    content, _usage = llm_chat_completions_create_with_usage(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        min_tokens=min_tokens,
        temperature=temperature,
        top_p=top_p,
        usage_stage=usage_stage,
        response_format=response_format,
    )
    return content


def llm_chat_completions_create_with_usage(
    *,
    model: Optional[str] = None,
    messages: List[Dict[str, str]],
    max_tokens: int = 512,
    min_tokens: int = 0,
    temperature: float = _DEFAULT_TEMPERATURE,
    top_p: float = _DEFAULT_TOP_P,
    usage_stage: Optional[str] = None,
    response_format: Optional[Dict[str, object]] = None,
) -> Tuple[str, Optional[Dict[str, int]]]:
    max_tokens = _clamp_int(max_tokens, min_value=16, max_value=max(32, _MAX_CHAT_TOKENS_CAP))
    _ = _clamp_int(min_tokens, min_value=0, max_value=max_tokens)
    content, usage, _model_used = _chat(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        temperature=_normalize_temperature(temperature),
        top_p=_normalize_top_p(top_p),
        usage_stage=usage_stage,
        response_format=response_format,
    )
    return content, usage
