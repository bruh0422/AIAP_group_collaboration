"""
calculator module - Lightweight Expression and Step Calculator for State Machine Actions.
"""

from typing import List, Union


def power(base: float, exp: float) -> Union[float, complex]:
    """Return base raised to exp using Python's exponentiation semantics.

    Zero raised to a negative exponent raises ZeroDivisionError.
    """
    return base ** exp


class CalculatorError(Exception):
    """Raised for calculation errors like division by zero or invalid operators."""
    pass


class Calculator:
    """
    Step-based calculator that maintains a running value and history.
    Ideal for unit testing arithmetic transitions and step evaluations.
    """

    def __init__(self, initial_value: float = 0.0):
        self.value: float = float(initial_value)
        self.history: List[str] = [f"init={self.value}"]

    def add(self, amount: float) -> float:
        """Add amount to current value."""
        self.value += amount
        self.history.append(f"+{amount} -> {self.value}")
        return self.value

    def subtract(self, amount: float) -> float:
        """Subtract amount from current value."""
        self.value -= amount
        self.history.append(f"-{amount} -> {self.value}")
        return self.value

    def multiply(self, factor: float) -> float:
        """Multiply current value by factor."""
        self.value *= factor
        self.history.append(f"*{factor} -> {self.value}")
        return self.value

    def divide(self, divisor: float) -> float:
        """Divide current value by divisor."""
        if divisor == 0:
            raise CalculatorError("Division by zero is undefined")
        self.value /= divisor
        self.history.append(f"/{divisor} -> {self.value}")
        return self.value

    def reset(self, value: float = 0.0) -> None:
        """Reset calculator value and history."""
        self.value = float(value)
        self.history = [f"reset={self.value}"]
