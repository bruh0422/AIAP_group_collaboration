"""
Unit tests for Calculator module.
"""

import unittest
from src.calculator import Calculator, CalculatorError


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
