def test_parse_day_valid():
    assert ht.parse_day("2026-12-07") == date(2026, 12, 7)


def test_parse_day_bad_format():
    with pytest.raises(ValueError):
        ht.parse_day("2026-13-45")


def test_parse_day_future_rejected():
    with pytest.raises(ValueError):
        ht.parse_day("2999-01-01")


def test_complete_habit_on_past_day():
    habits = []
    ht.add_habit(habits, "read")
    ht.complete_habit(habits, "read", day=date(2026, 12, 7))
    assert habits[0]["done_dates"] == ["2026-12-07"]