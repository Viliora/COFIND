"""policy_violation dari LLM harus menghentikan pipeline seperti guardrail regex."""

import unittest

from free_text_guardrails import REFUSAL_MESSAGES, RISK_HARMFUL_REQUEST
from free_text_query_handling import QUERY_CLASS_POLICY, merge_query_classification


class LlmPolicyViolationTest(unittest.TestCase):
    def test_llm_policy_violation_exits_early(self):
        merged = merge_query_classification(
            'teks berbahaya',
            llm_query_class='policy_violation',
            llm_classification_trusted=True,
        )
        self.assertEqual(merged['query_class'], QUERY_CLASS_POLICY)
        self.assertEqual(merged['query_class_source'], 'llm')
        self.assertTrue(merged['early_exit'])
        self.assertEqual(merged['response_message'], REFUSAL_MESSAGES[RISK_HARMFUL_REQUEST])
        self.assertFalse(merged['presupposition_verification']['verified'])

    def test_policy_alias_from_llm_exits_early(self):
        merged = merge_query_classification(
            'x',
            llm_query_class='toxic',
            llm_classification_trusted=True,
        )
        self.assertTrue(merged['early_exit'])

    def test_standard_query_still_runs(self):
        merged = merge_query_classification(
            'wifi kencang',
            llm_query_class='standard',
            llm_classification_trusted=True,
        )
        self.assertFalse(merged['early_exit'])
        self.assertIsNone(merged['response_message'])


if __name__ == '__main__':
    unittest.main()
