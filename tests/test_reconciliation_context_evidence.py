import copy
import unittest
from processing.reconciliation_context_evidence import evaluate_context_evidence as evaluate


class ContextEvidenceTests(unittest.TestCase):
    def test_identical(self):
        self.assertEqual(evaluate('We should deploy the website today', 'We should deploy the website today')['classification'], 'shared_phrase_consistent')

    def test_trailing_negation_boundary(self):
        x = evaluate('in terms of an investment and just what we have to say',
                     'like doable in terms of an investment and just what we have to say like no we')
        self.assertEqual(x['classification'], 'unmatched_context_difference')
        self.assertTrue(x['context']['boundary_sensitive_difference'])

    def test_truncated_sentence(self):
        x = evaluate('The way she is calling things makes it confusing because I',
                     'The way she is calling things makes it confusing because I cannot find it')
        self.assertEqual(x['classification'], 'unmatched_context_difference')

    def test_internal_negation(self):
        x = evaluate('We should deploy the website today', 'We should not deploy the website today')
        self.assertEqual(x['classification'], 'potential_meaning_conflict')

    def test_internal_number(self):
        x = evaluate('The prescribed dose is 5 mg today for the patient', 'The prescribed dose is 50 mg today for the patient')
        self.assertEqual(x['classification'], 'potential_meaning_conflict')

    def test_internal_unit(self):
        x = evaluate('The prescribed dose is 5 mg today for the patient', 'The prescribed dose is 5 g today for the patient')
        self.assertEqual(x['classification'], 'potential_meaning_conflict')

    def test_short(self):
        self.assertEqual(evaluate('Yes', 'Yes')['classification'], 'insufficient_alignment')

    def test_unrelated(self):
        self.assertEqual(evaluate('blue fish', 'yellow table')['classification'], 'insufficient_alignment')

    def test_prefix_extension(self):
        self.assertEqual(evaluate('We should deploy the website', 'Well we should deploy the website')['classification'], 'unmatched_context_difference')

    def test_suffix_extension(self):
        self.assertEqual(evaluate('We should deploy the website', 'We should deploy the website tomorrow')['classification'], 'unmatched_context_difference')

    def test_no_mutation_and_determinism(self):
        a = 'We should deploy the website today'
        b = 'We should not deploy the website today'
        x = evaluate(a, b)
        self.assertEqual(x, evaluate(a, b))
        self.assertEqual(x, copy.deepcopy(x))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            evaluate(None, 'hello')

    def test_bound(self):
        with self.assertRaises(ValueError):
            evaluate('word ' * 513, 'word')

    def test_no_duplicate_verdict(self):
        x = evaluate('We should deploy the website', 'We should deploy the website')
        self.assertNotIn('is_duplicate', x)
        self.assertNotIn('delete', x)

    def test_base_flags_preserved(self):
        x = evaluate('We should deploy the website today', 'We should not deploy the website today')
        self.assertTrue(x['base_evidence']['review_flags']['negation_mismatch'])


if __name__ == '__main__':
    unittest.main()
