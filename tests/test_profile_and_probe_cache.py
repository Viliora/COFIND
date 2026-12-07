"""Cache profil toko (Fase 1) dan cache probe LLM."""

import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')

import llm_backend
from retrieval import profile_cache as profile_cache


class ProfileCacheTests(unittest.TestCase):
    def setUp(self):
        profile_cache.clear_profile_cache()
        self.calls = {'ids': 0, 'fac': 0, 'build': 0}

    def tearDown(self):
        profile_cache.clear_profile_cache()

    def _run(self, fingerprint):
        def load_ids():
            self.calls['ids'] += 1
            return ['a', 'b']

        def load_fac():
            self.calls['fac'] += 1
            return {'a': {'x': 1}}

        def build(ids, facilities_index=None):
            self.calls['build'] += 1
            return [{'place_id': p, 'reviews': [{'text': 't'}]} for p in ids], ['c']

        return profile_cache.cached_profiles(
            load_place_ids=load_ids,
            load_facilities=load_fac,
            build_profiles=build,
            fingerprint=fingerprint,
        )

    def test_hit_when_fingerprint_unchanged(self):
        first = self._run(lambda: 'v1')
        second = self._run(lambda: 'v1')
        self.assertEqual((first['cache'], second['cache']), ('miss', 'hit'))
        self.assertEqual(self.calls, {'ids': 1, 'fac': 1, 'build': 1})
        self.assertEqual(second['place_ids'], ['a', 'b'])
        self.assertEqual(second['shops_without_reviews'], ['c'])

    def test_miss_when_data_changes(self):
        self._run(lambda: 'v1')
        again = self._run(lambda: 'v2')
        self.assertEqual(again['cache'], 'miss')
        self.assertEqual(self.calls['build'], 2)

    def test_hit_returns_independent_copies(self):
        self._run(lambda: 'v1')
        hit = self._run(lambda: 'v1')
        hit['profiles'][0]['reviews'].append({'text': 'mutasi'})
        hit['facilities_index']['a']['x'] = 99
        again = self._run(lambda: 'v1')
        self.assertEqual(len(again['profiles'][0]['reviews']), 1)
        self.assertEqual(again['facilities_index']['a']['x'], 1)

    def test_bypass_when_fingerprint_fails_or_disabled(self):
        self.assertEqual(self._run(lambda: None)['cache'], 'bypass')
        self.assertEqual(self._run(lambda: None)['cache'], 'bypass')
        self.assertEqual(self.calls['build'], 2)
        with patch.dict(os.environ, {'COFIND_PROFILE_CACHE': 'false'}):
            self.assertEqual(self._run(lambda: 'v1')['cache'], 'bypass')

    def test_expires_after_max_age(self):
        self._run(lambda: 'v1')
        with (
            patch.dict(os.environ, {'COFIND_PROFILE_CACHE_MAX_AGE': '1'}),
            patch(
                'retrieval.profile_cache.time.time',
                return_value=profile_cache._entry['stored_at'] + 5,
            ),
        ):
            self.assertEqual(self._run(lambda: 'v1')['cache'], 'miss')

    def test_empty_corpus_not_cached(self):
        out = profile_cache.cached_profiles(
            load_place_ids=lambda: [],
            load_facilities=lambda: {},
            build_profiles=lambda *a, **k: ([], []),
            fingerprint=lambda: 'v1',
        )
        self.assertEqual(out['place_ids'], [])
        self.assertIsNone(profile_cache._entry)

    def test_fingerprint_failure_returns_none(self):
        with patch('core.db.get_connection', side_effect=RuntimeError('db down')):
            self.assertIsNone(profile_cache.data_fingerprint())


class ProbeCacheTests(unittest.TestCase):
    def setUp(self):
        llm_backend.clear_llm_probe_cache()
        self.token = llm_backend.begin_llm_run_route()

    def tearDown(self):
        llm_backend.reset_llm_run_route(self.token)
        llm_backend.clear_llm_probe_cache()

    def _patched(self, probe):
        return (
            patch.object(llm_backend, 'gemini_client', MagicMock()),
            patch.object(llm_backend, 'hf_client', MagicMock()),
            patch.object(llm_backend, '_probe_provider_once', side_effect=probe),
        )

    def test_second_run_uses_cache(self):
        p1, p2, p3 = self._patched([(True, None)])
        with p1, p2, p3 as probe:
            first = llm_backend.probe_llm_for_recommendation_run(use_cache=True)
            second = llm_backend.probe_llm_for_recommendation_run(use_cache=True)
        self.assertEqual(probe.call_count, 1)
        self.assertEqual((first.mode, second.mode), ('gemini', 'gemini'))
        self.assertTrue(second.reason.endswith('_cached'))
        self.assertEqual(llm_backend.get_llm_run_route().mode, 'gemini')

    def test_default_never_uses_cache(self):
        p1, p2, p3 = self._patched([(True, None), (True, None)])
        with p1, p2, p3 as probe:
            llm_backend.probe_llm_for_recommendation_run()
            llm_backend.probe_llm_for_recommendation_run()
        self.assertEqual(probe.call_count, 2)

    def test_off_is_not_cached(self):
        p1, p2, p3 = self._patched([(False, 'quota'), (False, 'quota'), (True, None)])
        with p1, p2, p3:
            off = llm_backend.probe_llm_for_recommendation_run(use_cache=True)
            ok = llm_backend.probe_llm_for_recommendation_run(use_cache=True)
        self.assertEqual(off.mode, 'off')
        self.assertEqual(ok.mode, 'gemini')

    def test_ttl_expiry_and_disable(self):
        p1, p2, p3 = self._patched([(True, None), (True, None)])
        with p1, p2, p3 as probe:
            llm_backend.probe_llm_for_recommendation_run(use_cache=True)
            with patch.object(llm_backend, 'COFIND_LLM_PROBE_CACHE_SECONDS', 0.0):
                llm_backend.probe_llm_for_recommendation_run(use_cache=True)
        self.assertEqual(probe.call_count, 2)

    def test_async_probe_sets_route_in_caller_context(self):
        p1, p2, p3 = self._patched([(True, None)])
        with p1, p2, p3:
            future = llm_backend.start_llm_probe()
            route = llm_backend.finish_llm_probe(future)
        self.assertEqual(route.mode, 'gemini')
        self.assertEqual(llm_backend.get_llm_run_route().mode, 'gemini')


if __name__ == '__main__':
    unittest.main()
