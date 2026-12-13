"""POST /api/events: allow-list, batas ukuran, tamu vs user login. Tanpa DB."""

from __future__ import annotations

import json
import unittest
from unittest.mock import patch

import app as app_module
from features import events as events_module


class CleanEventTests(unittest.TestCase):
    def test_unknown_event_names_are_dropped(self):
        self.assertIsNone(events_module.clean_event({'name': 'drop_table'}))
        self.assertIsNone(events_module.clean_event({'name': ''}))
        self.assertIsNone(events_module.clean_event('shop_view'))
        self.assertIsNone(events_module.clean_event({'name': 123}))

    def test_known_event_keeps_place_run_and_primitive_props(self):
        event = events_module.clean_event(
            {
                'name': 'rec_route_click',
                'place_id': 'p' * 300,
                'run_id': 'r1',
                'props': {'rank': 2, 'ok': True, 'nested': {'a': 1}, 'list': [1], 'x' * 40: 1},
            }
        )
        self.assertEqual(event['event_name'], 'rec_route_click')
        self.assertEqual(len(event['place_id']), 128)
        self.assertEqual(json.loads(event['props']), {'rank': 2, 'ok': True})

    def test_long_string_props_are_truncated_and_oversized_props_dropped(self):
        event = events_module.clean_event({'name': 'app_open', 'props': {'path': '/' + 'a' * 500}})
        self.assertEqual(len(json.loads(event['props'])['path']), 64)
        big = {f'k{i}': 'z' * 64 for i in range(events_module.MAX_PROP_KEYS)}
        with patch.object(events_module, 'MAX_PROPS_CHARS', 50):
            self.assertIsNone(
                events_module.clean_event({'name': 'app_open', 'props': big})['props']
            )

    def test_batch_is_capped_and_filtered(self):
        raw = [{'name': 'shop_view'}] * 30 + [{'name': 'nope'}]
        self.assertEqual(len(events_module.clean_events(raw)), events_module.MAX_EVENTS_PER_REQUEST)
        self.assertEqual(events_module.clean_events('bukan list'), [])

    def test_anon_id_must_look_like_a_random_id(self):
        self.assertEqual(
            events_module.clean_anon_id('3f2b9c1e-aaaa-bbbb-cccc-123456789012'),
            '3f2b9c1e-aaaa-bbbb-cccc-123456789012',
        )
        for bad in ('short', 'has space in it!!', None, 5, 'x' * 65):
            self.assertIsNone(events_module.clean_anon_id(bad))


class EventRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()

    def _post(self, payload, user=None):
        with (
            patch('api.event_routes.get_optional_authenticated_user', return_value=user),
            patch(
                'api.event_routes.record_events', side_effect=lambda events, **kw: len(events)
            ) as record,
        ):
            resp = self.client.post('/api/events', json=payload)
        return resp, record

    def test_guest_events_are_stored_without_user_id(self):
        resp, record = self._post(
            {
                'anon_id': 'anon-abcdef123456',
                'events': [{'name': 'shop_view', 'place_id': 'p1'}, {'name': 'bad'}],
            }
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json(), {'status': 'success', 'accepted': 1})
        _, kwargs = record.call_args
        self.assertIsNone(kwargs['user_id'])
        self.assertEqual(kwargs['anon_id'], 'anon-abcdef123456')

    def test_logged_in_user_id_is_attached(self):
        resp, record = self._post(
            {'events': [{'name': 'maps_click', 'place_id': 'p1'}]}, user={'id': 7}
        )
        self.assertEqual(resp.get_json()['accepted'], 1)
        self.assertEqual(record.call_args.kwargs['user_id'], 7)

    def test_garbage_bodies_get_200_with_zero_accepted(self):
        for payload in (None, [], 'teks', {'events': 'x'}, {'events': [{'name': 'zzz'}]}):
            with self.subTest(payload=payload):
                resp, record = self._post(payload)
                self.assertEqual(resp.status_code, 200)
                self.assertEqual(resp.get_json()['accepted'], 0)

    def test_oversized_body_is_ignored(self):
        with patch('api.event_routes.record_events') as record:
            resp = self.client.post(
                '/api/events',
                data=json.dumps({'events': [{'name': 'shop_view', 'place_id': 'x' * 20000}]}),
                content_type='application/json',
            )
        self.assertEqual(resp.get_json()['accepted'], 0)
        record.assert_not_called()


class RecordEventsTests(unittest.TestCase):
    def test_inserts_every_event_in_one_commit(self):
        calls, state = [], {'committed': 0}

        class Cur:
            def execute(self, sql, params=()):
                calls.append((sql, params))

        class Conn:
            def cursor(self):
                return Cur()

            def commit(self):
                state['committed'] += 1

            def close(self):
                pass

        events = events_module.clean_events([{'name': 'shop_view', 'place_id': 'p1'}] * 3)
        with (
            patch.object(events_module, 'ensure_app_events_table', return_value=True),
            patch.object(events_module, 'get_connection', return_value=Conn()),
        ):
            stored = events_module.record_events(events, user_id=None, anon_id='anon-abcdef123456')
        self.assertEqual((stored, state['committed'], len(calls)), (3, 1, 3))
        self.assertEqual(calls[0][1][:4], ('shop_view', None, 'anon-abcdef123456', 'p1'))

    def test_returns_zero_when_table_unavailable(self):
        with patch.object(events_module, 'ensure_app_events_table', return_value=False):
            events = events_module.clean_events([{'name': 'shop_view'}])
            self.assertEqual(events_module.record_events(events, user_id=None, anon_id=None), 0)


if __name__ == '__main__':
    unittest.main()
