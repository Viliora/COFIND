import unittest
from unittest.mock import MagicMock, patch

from generation import llm


class _HttpError(Exception):
    """Meniru error SDK OpenAI yang membawa kode status HTTP."""

    def __init__(self, status_code: int):
        super().__init__(f'Error code: {status_code}')
        self.status_code = status_code


class APITimeoutError(Exception):
    """Nama kelas sama dengan openai.APITimeoutError (dicocokkan lewat nama)."""


class LlmRetryTests(unittest.TestCase):
    def setUp(self):
        # Satu retry (bawaan) tanpa menunggu backoff sungguhan.
        patcher_retries = patch.object(llm, '_MAX_RETRIES', 1)
        patcher_sleep = patch.object(llm.time, 'sleep', lambda _s: None)
        patcher_retries.start()
        patcher_sleep.start()
        self.addCleanup(patcher_retries.stop)
        self.addCleanup(patcher_sleep.stop)

    def _calls_until_failure(self, error: Exception) -> int:
        func = MagicMock(side_effect=error)
        with self.assertRaises(type(error)):
            llm._call_with_retry(func)
        return func.call_count

    def test_bad_request_is_not_retried(self):
        self.assertEqual(self._calls_until_failure(_HttpError(400)), 1)

    def test_auth_error_is_not_retried(self):
        self.assertEqual(self._calls_until_failure(_HttpError(401)), 1)

    def test_rate_limit_is_retried_once(self):
        self.assertEqual(self._calls_until_failure(_HttpError(429)), 2)

    def test_server_error_is_retried_once(self):
        self.assertEqual(self._calls_until_failure(_HttpError(500)), 2)

    def test_timeout_is_retried_once(self):
        self.assertEqual(self._calls_until_failure(TimeoutError('habis waktu')), 2)

    def test_sdk_timeout_error_is_retried_once(self):
        self.assertEqual(self._calls_until_failure(APITimeoutError('Request timed out.')), 2)

    def test_unknown_error_is_not_retried(self):
        self.assertEqual(self._calls_until_failure(ValueError('bug pemanggil')), 1)

    def test_returns_result_after_transient_error(self):
        func = MagicMock(side_effect=[_HttpError(429), 'ok'])
        self.assertEqual(llm._call_with_retry(func), 'ok')
        self.assertEqual(func.call_count, 2)


class LlmTimeoutConfigTests(unittest.TestCase):
    def test_default_timeout_is_45_seconds(self):
        with patch.dict('os.environ', {}, clear=False):
            with patch.dict('os.environ', {'COFIND_LLM_TIMEOUT_SECONDS': ''}):
                self.assertEqual(llm._timeout_seconds(), 45.0)

    def test_timeout_reads_env(self):
        with patch.dict('os.environ', {'COFIND_LLM_TIMEOUT_SECONDS': '30'}):
            self.assertEqual(llm._timeout_seconds(), 30.0)

    def test_invalid_timeout_falls_back_to_default(self):
        with patch.dict('os.environ', {'COFIND_LLM_TIMEOUT_SECONDS': 'abc'}):
            self.assertEqual(llm._timeout_seconds(), 45.0)

    def test_timeout_has_a_floor(self):
        with patch.dict('os.environ', {'COFIND_LLM_TIMEOUT_SECONDS': '1'}):
            self.assertEqual(llm._timeout_seconds(), 5.0)

    def test_client_is_built_with_timeout_and_no_sdk_retries(self):
        if llm.gemini_client is None:
            self.skipTest('GEMINI_API_KEY tidak di-set; klien tidak dibuat')
        self.assertEqual(llm.gemini_client.max_retries, 0)
        self.assertEqual(llm.gemini_client.timeout, llm.LLM_TIMEOUT_SECONDS)


if __name__ == '__main__':
    unittest.main()
