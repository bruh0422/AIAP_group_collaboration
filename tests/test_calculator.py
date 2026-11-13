"""
Unit tests for Calculator module.
"""

import unittest
from src.calculator import Calculator, CalculatorError, power


class TestPower(unittest.TestCase):
    def test_integer_exponents(self):
        for base, exp, expected in [(2, 3, 8), (-2, 3, -8), (-2, 2, 4)]:
            with self.subTest(base=base, exp=exp):
                self.assertEqual(power(base, exp), expected)

    def test_zero_exponent(self):
        self.assertEqual(power(5, 0), 1)
        self.assertEqual(power(0, 0), 1)

    def test_zero_base(self):
        self.assertEqual(power(0, 3), 0)

    def test_negative_exponent(self):
        self.assertAlmostEqual(power(2, -3), 0.125)

    def test_fractional_exponent(self):
        self.assertAlmostEqual(power(9, 0.5), 3.0)

    def test_negative_base_fractional_exponent(self):
        self.assertAlmostEqual(power(-1, 0.5), 1j)

    def test_zero_base_negative_exponent_raises(self):
        with self.assertRaises(ZeroDivisionError):
            power(0, -1)


class TestCalculator(unittest.TestCase):
    def setUp(self):
        self.calc = Calculator(10.0)

    def test_basic_arithmetic(self):
        self.assertEqual(self.calc.add(5.0), 15.0)
        self.assertEqual(self.calc.subtract(3.0), 12.0)
        self.assertEqual(self.calc.multiply(2.0), 24.0)
        self.assertEqual(self.calc.divide(4.0), 6.0)

    def test_divide_by_zero_raises_error(self):
        with self.assertRaises(CalculatorError):
            self.calc.divide(0.0)

    def test_history_and_reset(self):
        self.calc.add(10.0)
        self.assertEqual(len(self.calc.history), 2)
        self.calc.reset(0.0)
        self.assertEqual(self.calc.value, 0.0)
        self.assertEqual(self.calc.history, ["reset=0.0"])


if __name__ == "__main__":
    unittest.main()
