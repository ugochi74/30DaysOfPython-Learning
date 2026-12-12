from decimal import Decimal

import pytest

from calculator import Calculator, CalcError, format_number


def calc(text):
    return Calculator().evaluate(text)


def test_order_of_operations():
    assert calc("2 + 3 * 4") == 14


def test_parentheses():
    assert calc("(2 + 3) * 4") == 20


def test_decimal_accuracy():
    assert calc("0.1 + 0.2") == Decimal("0.3")


def test_percent_added_to_a_price():
    assert calc("200 + 10%") == 220


def test_percent_taken_off_a_price():
    assert calc("200 - 10%") == 180


def test_plain_percent():
    assert calc("50%") == Decimal("0.5")


def test_negative_numbers_and_powers():
    assert calc("-2 ^ 2") == -4
    assert calc("2 ^ -1") == Decimal("0.5")


def test_ans_uses_previous_result():
    c = Calculator()
    c.evaluate("2 + 2")
    assert c.evaluate("ans * 3") == 12


def test_history_is_recorded():
    c = Calculator()
    c.evaluate("1 + 1")
    assert c.history == ["1 + 1 = 2"]


@pytest.mark.parametrize("bad", ["", "2 +", "abc", "(2 + 3", "2 $ 3", "1 / 0", "(-8) ^ 0.5"])
def test_bad_input_raises_calc_error(bad):
    with pytest.raises(CalcError):
        calc(bad)


def test_format_number():
    assert format_number(Decimal(1) / Decimal(3)) == "0.3333333333"
    assert format_number(Decimal("100")) == "100"
    assert format_number(Decimal("2.50")) == "2.5"