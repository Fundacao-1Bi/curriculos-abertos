import json
import unittest
from decimal import Decimal
from pipeline.json_exact_values import diagnostic_json_bytes, json_values_equal


def parse(value):
    return json.loads(value, parse_float=Decimal)


class JsonExactValuesTest(unittest.TestCase):
    def test_numeric_representation_can_differ_without_losing_value(self):
        self.assertTrue(json_values_equal(parse('{"n":1}'), parse('{"n":1.0}')))
        self.assertTrue(json_values_equal(parse('[0.010, -0.0]'), parse('[0.01, 0]')))

    def test_boolean_is_not_number(self):
        self.assertFalse(json_values_equal(parse('{"n":true}'), parse('{"n":1}')))
        self.assertFalse(json_values_equal(parse('[false]'), parse('[0]')))

    def test_precision_is_not_rounded_to_binary_float(self):
        self.assertFalse(json_values_equal(parse('1.0000000000000001'), parse('1')))
        self.assertFalse(json_values_equal(parse('9007199254740993.0'), parse('9007199254740992')))

    def test_structure_and_unparsed_floats_fail_closed(self):
        self.assertFalse(json_values_equal(parse('[1,2]'), parse('[2,1]')))
        self.assertFalse(json_values_equal({'a': 1}, {'a': 1, 'b': None}))
        self.assertFalse(json_values_equal(1.0, 1))
        self.assertFalse(json_values_equal(1.0, 1.0))

    def test_diagnostic_digest_encoding_preserves_precision_and_bounds_zero(self):
        self.assertEqual(diagnostic_json_bytes(parse('1.0000000000000001')), b'1.0000000000000001')
        self.assertEqual(diagnostic_json_bytes(parse('9007199254740993.0')), b'9007199254740993.0')
        self.assertEqual(diagnostic_json_bytes(parse('1.0')), b'1.0')
        with self.assertRaises(ValueError): diagnostic_json_bytes(Decimal('0e-1000000000'))
        with self.assertRaises(ValueError): diagnostic_json_bytes(1.0)


if __name__ == '__main__':
    unittest.main()
