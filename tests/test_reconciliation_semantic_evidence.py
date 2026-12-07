import copy
import unittest

from processing.reconciliation_semantic_evidence import evaluate_semantic_evidence as evaluate


class SemanticEvidenceTests(unittest.TestCase):
    def test_negation(self):
        self.assertTrue(evaluate('We should deploy today', 'We should not deploy today')['review_flags']['negation_mismatch'])

    def test_numeric(self):
        self.assertTrue(evaluate('The dose is 5 mg', 'The dose is 50 mg')['review_flags']['numeric_mismatch'])

    def test_unit(self):
        self.assertTrue(evaluate('The dose is 20 mg', 'The dose is 20 g')['review_flags']['unit_mismatch'])

    def test_measurement_pair(self):
        self.assertTrue(evaluate('Use 5 mg then 10 g', 'Use 5 g then 10 mg')['review_flags']['measurement_mismatch'])

    def test_ordered_overlap(self):
        r = evaluate('We need to review the deployment plan', 'Review the deployment plan before Friday')
        self.assertTrue(r['ordered_phrase']['substantial'])
        self.assertEqual(r['ordered_phrase']['token_count'], 4)

    def test_short_yes(self):
        r = evaluate('Yes', 'Yes')
        self.assertIn('short_utterance', r['reasons'])
        self.assertFalse(r['ordered_phrase']['substantial'])

    def test_no_automatic_verdict(self):
        r = evaluate('Please review the project plan', 'Please review the project plan')
        self.assertNotIn('duplicate', r)
        self.assertEqual(r['reasons'], [])

    def test_no_mutation(self):
        a, b = 'We should not deploy', 'We should deploy'
        before = copy.deepcopy((a, b))
        evaluate(a, b)
        self.assertEqual((a, b), before)

    def test_determinism(self):
        self.assertEqual(evaluate('Alpha beta gamma', 'Beta gamma delta'), evaluate('Alpha beta gamma', 'Beta gamma delta'))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            evaluate(None, 'text')

    def test_bounded(self):
        with self.assertRaises(ValueError):
            evaluate('word ' * 513, 'word')

    def test_case_insensitive(self):
        self.assertEqual(evaluate('Review the Deployment Plan', 'review the deployment plan')['reasons'], [])

    def test_repeated_negation(self):
        self.assertTrue(evaluate('not not today', 'not today')['review_flags']['negation_mismatch'])

    def test_unmatched_numbers(self):
        self.assertTrue(evaluate('We saw 15 results', 'We saw 16 results')['review_flags']['numeric_mismatch'])

    def test_empty(self):
        self.assertIn('insufficient_ordered_phrase_evidence', evaluate('', '')['reasons'])


if __name__ == '__main__':
    unittest.main()
