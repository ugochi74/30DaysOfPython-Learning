from datetime import date, timedelta
from decimal import Decimal

import pytest

import farm_ledger as fl


def sample():
    entries = []
    fl.add_entry(entries, "income", Decimal("1000"), "sales", "maize", day=date(2026, 12, 1))
    fl.add_entry(entries, "expense", Decimal("300"), "seeds", "maize", day=date(2026, 12, 2))
    fl.add_entry(entries, "expense", Decimal("200"), "feed", "poultry", day=date(2026, 11, 20))
    return entries


def test_add_entry_normalises_text_and_assigns_ids():
    entries = []
    a = fl.add_entry(entries, "expense", Decimal("5"), "  Feed ", " Poultry ")
    b = fl.add_entry(entries, "income", Decimal("9"), "sales")
    assert (a["id"], b["id"]) == (1, 2)
    assert a["category"] == "feed" and a["enterprise"] == "poultry"
    assert b["enterprise"] == "general"


def test_add_entry_rejects_bad_type_and_empty_category():
    with pytest.raises(ValueError):
        fl.add_entry([], "gift", Decimal("5"), "x")
    with pytest.raises(ValueError):
        fl.add_entry([], "expense", Decimal("5"), "   ")


def test_ids_are_not_reused_after_delete():
    entries = sample()
    fl.delete_entry(entries, 3)
    assert fl.add_entry(entries, "expense", Decimal("1"), "x")["id"] == 3
    fl.delete_entry(entries, 1)
    assert fl.add_entry(entries, "expense", Decimal("1"), "x")["id"] == 4


def test_delete_unknown_id():
    with pytest.raises(ValueError):
        fl.delete_entry(sample(), 99)


def test_totals():
    assert fl.totals(sample()) == (Decimal("1000"), Decimal("500"))


def test_totals_of_empty_ledger():
    assert fl.totals([]) == (Decimal(0), Decimal(0))


def test_group_totals_by_enterprise():
    groups = fl.group_totals(sample(), "enterprise")
    assert groups["maize"] == (Decimal("1000"), Decimal("300"))
    assert groups["poultry"] == (Decimal(0), Decimal("200"))


def test_select_month():
    december = fl.select_month(sample(), "2026-12")
    assert len(december) == 2
    assert fl.totals(december) == (Decimal("1000"), Decimal("300"))


def test_select_month_rejects_bad_month():
    with pytest.raises(ValueError):
        fl.select_month(sample(), "2026-13")


@pytest.mark.parametrize("text, expected", [("45,000.5", "45000.50"), ("10", "10.00"), (" 0.1 ", "0.10")])
def test_parse_amount_valid(text, expected):
    assert fl.parse_amount(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["abc", "0", "-5", "NaN", "Infinity", ""])
def test_parse_amount_invalid(text):
    with pytest.raises(ValueError):
        fl.parse_amount(text)


def test_parse_day_rules():
    assert fl.parse_day("2026-12-07") == date(2026, 12, 7)
    with pytest.raises(ValueError):
        fl.parse_day("2026-13-45")
    with pytest.raises(ValueError):
        fl.parse_day(str(date.today() + timedelta(days=1)))


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "ledger.json"
    entries = sample()
    fl.save_entries(entries, path)
    assert fl.load_entries(path) == entries


def test_export_csv(tmp_path):
    path = tmp_path / "out.csv"
    fl.export_csv(sample(), path)
    lines = path.read_text().strip().splitlines()
    assert lines[0] == "id,date,type,amount,category,enterprise,note"
    assert len(lines) == 4


# ---------- features added in version 2 ----------

def test_edit_entry_changes_only_given_fields():
    entries = sample()
    fl.edit_entry(entries, 2, amount=Decimal("350"), category=" Labour ")
    assert entries[1]["amount"] == "350"
    assert entries[1]["category"] == "labour"
    assert entries[1]["enterprise"] == "maize"


def test_edit_entry_can_clear_note():
    entries = sample()
    fl.edit_entry(entries, 1, note="first")
    fl.edit_entry(entries, 1, note="")
    assert entries[0]["note"] == ""


def test_edit_with_nothing_to_change():
    with pytest.raises(ValueError):
        fl.edit_entry(sample(), 1)


def test_failed_edit_leaves_entry_untouched():
    entries = sample()
    before = dict(entries[0])
    with pytest.raises(ValueError):
        fl.edit_entry(entries, 1, amount=Decimal("5"), category="   ")
    assert entries[0] == before


def test_edit_unknown_id():
    with pytest.raises(ValueError):
        fl.edit_entry(sample(), 99, amount=Decimal("5"))


def test_filter_by_category_and_type_and_enterprise():
    entries = sample()
    assert [e["id"] for e in fl.filter_entries(entries, category="Feed")] == [3]
    assert [e["id"] for e in fl.filter_entries(entries, kind="expense")] == [2, 3]
    assert [e["id"] for e in fl.filter_entries(entries, enterprise="MAIZE")] == [1, 2]


def test_filter_by_date_range_is_inclusive():
    entries = sample()
    result = fl.filter_entries(entries, start=date(2026, 12, 1), end=date(2026, 12, 1))
    assert [e["id"] for e in result] == [1]


def test_filter_combines_filters():
    entries = sample()
    result = fl.filter_entries(entries, month="2026-12", kind="expense")
    assert [e["id"] for e in result] == [2]


def test_filter_rejects_backwards_range():
    with pytest.raises(ValueError):
        fl.filter_entries(sample(), start=date(2026, 12, 5), end=date(2026, 12, 1))


def test_monthly_totals_in_order():
    assert fl.monthly_totals(sample()) == {
        "2026-11": (Decimal(0), Decimal("200")),
        "2026-12": (Decimal("1000"), Decimal("300")),
    }


def test_validate_entries_catches_damaged_data():
    with pytest.raises(ValueError):
        fl.validate_entries({"not": "a list"})
    with pytest.raises(ValueError):
        fl.validate_entries([{"id": 1}])
    bad = sample()
    bad[0]["amount"] = "lots"
    with pytest.raises(ValueError):
        fl.validate_entries(bad)


def test_load_exits_on_corrupt_file(tmp_path):
    path = tmp_path / "ledger.json"
    path.write_text("{ not json")
    with pytest.raises(SystemExit):
        fl.load_entries(path)


def test_save_keeps_a_backup_of_the_previous_version(tmp_path):
    path = tmp_path / "ledger.json"
    first = sample()
    fl.save_entries(first, path)
    second = sample()
    fl.add_entry(second, "income", Decimal("50"), "sales")
    fl.save_entries(second, path)
    assert fl.load_entries(path) == second
    assert fl.load_entries(tmp_path / "ledger.json.bak") == first
    assert not (tmp_path / "ledger.json.tmp").exists()


def test_export_neutralises_spreadsheet_formulas(tmp_path):
    entries = []
    fl.add_entry(entries, "expense", Decimal("5"), "feed", note="=SUM(A1:A9)")
    path = tmp_path / "out.csv"
    fl.export_csv(entries, path)
    assert "'=SUM(A1:A9)" in path.read_text()