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


# ---------- features added in version 3: budgets, undo, reports ----------

def test_budget_states():
    entries = sample()  # December: seeds spent 300
    states = lambda limit: fl.budget_status(entries, {"seeds": limit}, "2026-12")[0]["state"]
    assert states("1000") == "OK"
    assert states("350") == "WARNING"   # 300 is at least 80% of 350
    assert states("300") == "WARNING"   # exactly at the limit is not over
    assert states("250") == "OVER"


def test_budget_ignores_other_months_and_income():
    rows = fl.budget_status(sample(), {"feed": "1000", "sales": "10"}, "2026-12")
    by_name = {r["category"]: r for r in rows}
    assert by_name["feed"]["spent"] == 0          # the feed expense was in November
    assert by_name["sales"]["spent"] == 0         # income never counts as spending


def test_budget_alert_messages():
    entries = sample()
    seeds_entry = entries[1]
    assert "OVER" in fl.budget_alert(entries, {"seeds": "250"}, seeds_entry)
    assert fl.budget_alert(entries, {"seeds": "5000"}, seeds_entry) is None
    assert fl.budget_alert(entries, {}, seeds_entry) is None
    assert fl.budget_alert(entries, {"sales": "1"}, entries[0]) is None  # income entry


def test_set_and_remove_budget():
    budgets = {}
    assert fl.set_budget(budgets, " Feed ", Decimal("500")) == "feed"
    assert budgets == {"feed": "500"}
    fl.remove_budget(budgets, "FEED")
    assert budgets == {}
    with pytest.raises(ValueError):
        fl.remove_budget(budgets, "feed")
    with pytest.raises(ValueError):
        fl.set_budget(budgets, "  ", Decimal("5"))


def test_budgets_save_and_load(tmp_path):
    path = tmp_path / "budgets.json"
    assert fl.load_budgets(path) == {}
    fl.save_budgets({"feed": "500"}, path)
    assert fl.load_budgets(path) == {"feed": "500"}


@pytest.mark.parametrize("content", ["{ nope", "[1, 2]", '{"feed": "-5"}', '{"feed": "abc"}', '{"feed": null}'])
def test_damaged_budget_file_exits_cleanly(tmp_path, content):
    path = tmp_path / "budgets.json"
    path.write_text(content)
    with pytest.raises(SystemExit):
        fl.load_budgets(path)


def test_undo_restores_previous_version_and_can_redo(tmp_path):
    path = tmp_path / "ledger.json"
    first = sample()
    fl.save_entries(first, path)
    second = sample()
    fl.add_entry(second, "income", Decimal("50"), "sales")
    fl.save_entries(second, path)

    assert fl.undo_last_change(path) == len(first)
    assert fl.load_entries(path) == first
    assert fl.undo_last_change(path) == len(second)   # undo again = redo
    assert fl.load_entries(path) == second


def test_undo_without_backup(tmp_path):
    with pytest.raises(ValueError):
        fl.undo_last_change(tmp_path / "ledger.json")


def test_undo_refuses_a_damaged_backup(tmp_path):
    path = tmp_path / "ledger.json"
    fl.save_entries(sample(), path)
    (tmp_path / "ledger.json.bak").write_text("garbage")
    with pytest.raises(ValueError):
        fl.undo_last_change(path)
    assert fl.load_entries(path) == sample()


def test_report_contents():
    report = fl.build_report(sample(), {"seeds": "250"}, "2026-12")
    assert report.startswith("# Farm report: 2026-12")
    assert "| **Profit** | **700.00** |" in report
    assert "## Biggest expenses" in report
    assert "| 2026-12-02 | seeds | maize | 300.00 |" in report
    assert "| seeds | 250.00 | 300.00 | -50.00 | OVER |" in report
    assert "feed" not in report.split("## By category")[1].split("##")[0]  # November's expense


def test_report_for_empty_month():
    assert "No entries recorded" in fl.build_report(sample(), {}, "2025-01")


def test_report_escapes_table_characters():
    entries = []
    fl.add_entry(entries, "expense", Decimal("5"), "feed", note="a|b")
    month = entries[0]["date"][:7]
    assert "a\\|b" in fl.build_report(entries, {}, month)


def test_report_rejects_bad_month():
    with pytest.raises(ValueError):
        fl.build_report(sample(), {}, "2026-99")