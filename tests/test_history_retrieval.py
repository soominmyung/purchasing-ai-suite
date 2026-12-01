"""
History retrieval (docs/history_retrieval.md): what a document's header says it is about, which
documents an analysis is given, and how a document filed under a similar supplier name is pointed
out without being added.
"""
import pytest

from conftest import history_text
from services import agents

ITEMS = [("610001", "Sandori Pork Dumpling 1kg"), ("610003", "Sandori Seasoned Seaweed 40g")]


def add(vs, supplier, date, name, **header):
    vs.ingest_history(history_text(supplier, date, f"Text of {name}.", **header), source=name)


def search(vs, supplier="Sandori Foods", items=ITEMS, as_of="2025-04-05"):
    return vs.search_history(supplier, items, as_of=as_of, months=12, per_scope=5)


# ----- the header

def test_the_header_says_what_a_document_is_about(store):
    header = store.parse_history_header(
        "Supplier: Sandori Foods\nItem: Sandori Seasoned Seaweed 40g, Sandori Dried Kelp 500g\n"
        "ItemCode: 610003, 610005\nDate: 20 March 2025\n\nThe text.")
    assert header == {"supplier": "Sandori Foods", "date": "2025-03-20", "item_codes": ["610003", "610005"],
                      "items": ["Sandori Seasoned Seaweed 40g", "Sandori Dried Kelp 500g"]}


@pytest.mark.parametrize("written, read", [
    ("2025-04-05", "2025-04-05"), ("5 April 2025", "2025-04-05"), ("5 Apr 2025", "2025-04-05"),
    ("April 5, 2025", "2025-04-05"), ("2025.04.05", "2025-04-05"),
    ("05/04/2025", "2025-04-05"),      # figures alone are read day first, as in the UK
    ("04/25/2025", "2025-04-25"),      # month first only where it cannot be a day
    ("spring 2025", ""),               # not a full date: left unread rather than guessed
])
def test_a_date_is_read_in_the_usual_written_forms(store, written, read):
    assert store.read_date(written) == read


def test_a_document_that_names_no_supplier_is_refused(store):
    with pytest.raises(ValueError, match="Supplier"):
        store.ingest_history("Date: 2025-03-01\n\nA memo with no supplier line.", source="memo.pdf")


def test_a_document_sent_twice_is_held_once(store):
    add(store, "Sandori Foods", "2025-03-01", "notice.pdf")
    add(store, "Sandori Foods", "2025-03-02", "notice.pdf")      # the same file, changed
    docs, _ = search(store)
    assert [d["date"] for d in docs] == ["2025-03-02"]


# ----- which documents an analysis is given

def test_only_documents_whose_header_names_the_supplier_are_used(store):
    add(store, "Sandori Foods", "2025-03-12", "a.pdf")
    add(store, "SANDORI-FOODS", "2025-03-11", "b.pdf")           # capitals and punctuation aside, the same name
    add(store, "Sandori Foods Ltd", "2025-03-10", "c.pdf")       # another name: not used
    add(store, "Kestrel Components", "2025-03-09", "d.pdf")      # another supplier
    docs, counts = search(store)
    assert [d["source"] for d in docs] == ["a.pdf", "b.pdf"]
    assert counts["matched"] == 2


@pytest.mark.parametrize("date, used", [
    ("2025-04-05", True),     # the snapshot date itself
    ("2025-04-06", False),    # after the snapshot
    ("2024-04-06", True),     # just inside the twelve months
    ("2024-04-05", False),    # twelve months before to the day: outside
])
def test_the_period_is_the_twelve_months_up_to_the_snapshot_date(store, date, used):
    add(store, "Sandori Foods", date, "a.pdf")
    docs, _ = search(store)
    assert bool(docs) is used


def test_the_five_most_recent_in_a_scope_are_given_and_the_rest_counted(store):
    for day in range(1, 8):
        add(store, "Sandori Foods", f"2025-03-{day:02d}", f"notice_{day}.pdf")
    docs, counts = search(store)
    assert [d["date"] for d in docs] == [f"2025-03-{day:02d}" for day in (7, 6, 5, 4, 3)]
    assert (counts["in_window"], counts["included"], counts["left_out"]) == (7, 5, 2)


def test_each_item_in_the_order_has_five_of_its_own(store):
    for day in range(1, 7):
        add(store, "Sandori Foods", f"2025-02-{day:02d}", f"supplier_{day}.pdf")
        add(store, "Sandori Foods", f"2025-03-{day:02d}", f"seaweed_{day}.pdf", code="610003")
    docs, counts = search(store)
    sources = {d["source"] for d in docs}
    assert len(docs) == 10 and counts["left_out"] == 2
    assert {f"seaweed_{day}.pdf" for day in range(2, 7)} <= sources      # the item's five most recent
    assert {f"supplier_{day}.pdf" for day in range(2, 7)} <= sources     # and the supplier's five


def test_an_item_is_matched_on_its_code_or_its_name(store):
    add(store, "Sandori Foods", "2025-03-01", "by_code.pdf", code="610003")
    add(store, "Sandori Foods", "2025-03-02", "by_name.pdf", item="sandori seasoned seaweed 40G")
    docs, _ = search(store, items=[("610003", "Sandori Seasoned Seaweed 40g")])
    assert {d["source"] for d in docs} == {"by_code.pdf", "by_name.pdf"}


def test_a_document_about_an_item_outside_the_order_counts_as_about_the_supplier(store):
    add(store, "Sandori Foods", "2025-03-01", "other_item.pdf", code="699999")
    docs, _ = search(store)
    assert [d["source"] for d in docs] == ["other_item.pdf"]


# ----- a similar supplier name: pointed out, never added

@pytest.mark.parametrize("a, b, alike", [
    ("Sandori Foods", "Sandori Foods Ltd", True),            # a word for the company's form
    ("Sandori Foods", "Sandori Foods Co., Ltd.", True),
    ("Smith & Sons", "Smith and Sons", True),
    ("Müller GmbH", "Muller", True),                         # accents
    ("한바다식품", "(주)한바다식품", True),
    ("Sandori Foods", "Sandori", True),                      # one contained in the other
    ("Sandori Foods", "Sandori Food", True),
    ("Sandori Foods", "Sandroi Foods", True),                # a letter or two apart
    ("Sandori Foods", "Sandori Farms", False),
    ("Sun Foods", "Sunny Foods", False),
    ("AB", "ABC Trading", False),                            # too short to go by
    ("Sandori Foods", "Kestrel Components", False),
])
def test_which_names_count_as_alike(store, a, b, alike):
    assert store.names_alike(a, b) is alike


@pytest.fixture
def three_spellings(store):
    """One supplier written three ways, and another supplier."""
    add(store, "Sandori Foods", "2025-03-12", "a.pdf")
    add(store, "SANDORI-FOODS", "2025-02-01", "b.pdf")
    for n, date in enumerate(("2025-03-20", "2025-01-15", "2024-11-02")):
        add(store, "Sandori Foods Ltd", date, f"ltd_{n}.pdf")
    add(store, "Sandori Foods Co., Ltd.", "2023-06-01", "old.pdf")       # alike, but before the period
    add(store, "Kestrel Components", "2025-03-01", "k.pdf")
    return store


def test_documents_under_a_similar_name_are_not_retrieved(three_spellings):
    docs, _ = search(three_spellings)
    assert [d["source"] for d in docs] == ["a.pdf", "b.pdf"]
    assert [d["supplier"] for d in agents.history_for_model(docs)] == ["Sandori Foods", "SANDORI-FOODS"]


def test_the_report_is_told_how_many_were_passed_over_and_under_which_name(three_spellings):
    notes = agents.history_notes("Sandori Foods", "2025-04-05")
    assert notes == [
        "History: 3 documents dated in the period searched are filed under a similar supplier name, "
        "'Sandori Foods Ltd', and were not used in this analysis. If it is the same supplier as 'Sandori Foods', "
        "correct the name on their Supplier line so that they are found."]


def test_a_supplier_with_nothing_under_its_own_name_is_told_too(three_spellings):
    notes = agents.history_notes("Sandori Foods Limited", "2025-04-05")
    assert len(notes) == 2 and "'Sandori Foods Ltd'" in notes[0] and "'Sandori Foods'" in notes[1]


def test_a_supplier_with_no_similar_name_gets_no_note(three_spellings):
    assert agents.history_notes("Kestrel Components", "2025-04-05") == []


def test_the_note_opens_the_report_and_reaches_no_model(three_spellings, group, analysis):
    notes = agents.history_notes("Sandori Foods", "2025-04-05")
    state = {"supplier": "Sandori Foods", "snapshot_date": "2025-04-05", "run_id": "RUN", "items": group["items"],
             "analysis_output": analysis, "history_docs": [], "data_issue_lines": [], "history_notes": notes}
    report = agents.report_node(state)["report_md"]
    opening = report.split("## Summary")[0]
    assert "## Data Issues Requiring Attention" in opening and notes[0] in opening
    assert "## Data Issues Requiring Attention" not in agents.report_node({**state, "history_notes": []})["report_md"]
    assert "similar supplier name" not in str(analysis)      # the analysis, with its references, is what the judge sees


def test_the_less_usual_of_two_similar_spellings_carries_the_warning(three_spellings):
    counts = three_spellings.supplier_document_counts()
    assert counts["sandorifoods"]["documents"] == 2 and counts["sandorifoodsltd"]["documents"] == 3
    assert three_spellings.similar_name_warning("Sandori Foods Ltd", counts) is None       # the usual one here
    warning = three_spellings.similar_name_warning("Sandori Foods", counts)
    assert "the store holds 3 under a similar name, 'Sandori Foods Ltd'" in warning
    assert three_spellings.similar_name_warning("Kestrel Components", counts) is None
