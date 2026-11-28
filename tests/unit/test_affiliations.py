"""Unit tests for `WikidataClient.iterate_affiliations` (docs/adr/0003-affiliations-query.md).

The client is driven through its public iterator with `execute_sparql_query`
faked, the same seam the social-handles tests use: inputs go in, SPARQL text and
normalized `AffiliationRecord`s come out.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List
from unittest.mock import patch

import pytest

from tests.conftest import affiliation_binding, sparql_response
from wikidata_collector import AffiliationRecord, InvalidFilterError, InvalidQIDError


def _responses(*pages: List[Dict[str, Any]]) -> List[Any]:
    """Wrap binding lists in the (response, proxy) shape `execute_sparql_query` returns."""
    return [(sparql_response(bindings), "direct") for bindings in pages]


class TestRecords:
    """One normalized record per spell."""

    def test_a_spell_becomes_one_record(self, make_client):
        """Person, organization, label, property and both dates are carried over."""
        client = make_client()
        row = affiliation_binding(
            "Q567",
            "Q49762",
            "Christian Democratic Union",
            "P102",
            start="1990-10-01T00:00:00Z",
            end="2021-12-08T00:00:00Z",
        )
        with patch.object(client, "execute_sparql_query", side_effect=_responses([row])):
            records = list(client.iterate_affiliations(person_qids=["Q567"], properties=["P102"]))

        assert records == [
            AffiliationRecord(
                person_qid="Q567",
                organization_qid="Q49762",
                organization_label="Christian Democratic Union",
                property="P102",
                start_date=datetime(1990, 10, 1, tzinfo=timezone.utc),
                end_date=datetime(2021, 12, 8, tzinfo=timezone.utc),
            )
        ]

    def test_several_spells_for_one_person_organization_and_property_stay_separate(
        self, make_client
    ):
        """A politician who left and rejoined a party has two spells, not one."""
        client = make_client()
        rows = [
            affiliation_binding(start="1980-01-01T00:00:00Z", end="1990-01-01T00:00:00Z"),
            affiliation_binding(start="2000-01-01T00:00:00Z"),
        ]
        with patch.object(client, "execute_sparql_query", side_effect=_responses(rows)):
            records = list(client.iterate_affiliations(person_qids=["Q567"], properties=["P102"]))

        assert [(r.start_date.year if r.start_date else None) for r in records] == [1980, 2000]
        assert {(r.person_qid, r.organization_qid, r.property) for r in records} == {
            ("Q567", "Q49762", "P102")
        }

    def test_a_spell_without_dates_yields_none_for_each_missing_date(self, make_client):
        """Missing P580 / P582 qualifiers are `None`, not an error."""
        client = make_client()
        rows = [
            affiliation_binding(organization="Q1", start="2001-01-01T00:00:00Z"),
            affiliation_binding(organization="Q2", end="2002-01-01T00:00:00Z"),
            affiliation_binding(organization="Q3"),
        ]
        with patch.object(client, "execute_sparql_query", side_effect=_responses(rows)):
            records = list(client.iterate_affiliations(person_qids=["Q567"], properties=["P102"]))

        assert [(r.organization_qid, r.start_date, r.end_date) for r in records] == [
            ("Q1", datetime(2001, 1, 1, tzinfo=timezone.utc), None),
            ("Q2", None, datetime(2002, 1, 1, tzinfo=timezone.utc)),
            ("Q3", None, None),
        ]

    def test_an_unparseable_date_yields_none(self, make_client):
        """An "unknown value" qualifier arrives as a blank-node IRI, not a date."""
        client = make_client()
        row = affiliation_binding(start="http://www.wikidata.org/.well-known/genid/abc")
        with patch.object(client, "execute_sparql_query", side_effect=_responses([row])):
            (record,) = client.iterate_affiliations(person_qids=["Q567"], properties=["P102"])

        assert record.start_date is None

    def test_a_statement_with_several_qualifier_values_is_still_one_spell(self, make_client):
        """Two P580 values on one statement expand to two rows; the spell takes the
        earliest start and the latest end."""
        client = make_client()
        rows = [
            affiliation_binding(
                statement="Q567-s1", start="1991-01-01T00:00:00Z", end="2000-01-01T00:00:00Z"
            ),
            affiliation_binding(
                statement="Q567-s1", start="1990-01-01T00:00:00Z", end="2001-01-01T00:00:00Z"
            ),
            affiliation_binding(statement="Q567-s1", start="1992-01-01T00:00:00Z"),
        ]
        with patch.object(client, "execute_sparql_query", side_effect=_responses(rows)):
            records = list(client.iterate_affiliations(person_qids=["Q567"], properties=["P102"]))

        assert [(r.start_date, r.end_date) for r in records] == [
            (datetime(1990, 1, 1, tzinfo=timezone.utc), datetime(2001, 1, 1, tzinfo=timezone.utc))
        ]


class TestBatching:
    """Person QIDs are split into VALUES batches of `affiliations_batch_size`."""

    def test_person_qids_are_split_into_batches_of_the_configured_size(self, make_client):
        """Five persons at batch size two make three requests, in input order."""
        client = make_client(affiliations_batch_size=2)
        with patch.object(
            client, "execute_sparql_query", side_effect=_responses([], [], [])
        ) as execute:
            list(
                client.iterate_affiliations(
                    person_qids=["Q1", "Q2", "Q3", "Q4", "Q5"], properties=["P102"]
                )
            )

        values_lines = [
            next(line for line in call.args[0].splitlines() if "VALUES ?person" in line)
            for call in execute.call_args_list
        ]
        assert values_lines == [
            "  VALUES ?person { wd:Q1 wd:Q2 }",
            "  VALUES ?person { wd:Q3 wd:Q4 }",
            "  VALUES ?person { wd:Q5 }",
        ]

    def test_records_from_every_batch_are_yielded_in_batch_order(self, make_client):
        """The iterator streams each batch's records before requesting the next."""
        client = make_client(affiliations_batch_size=1)
        with patch.object(
            client,
            "execute_sparql_query",
            side_effect=_responses(
                [affiliation_binding(person="Q1")], [affiliation_binding(person="Q2")]
            ),
        ):
            records = list(
                client.iterate_affiliations(person_qids=["Q1", "Q2"], properties=["P102"])
            )

        assert [record.person_qid for record in records] == ["Q1", "Q2"]

    def test_duplicate_person_qids_are_queried_once(self, make_client):
        """A repeated person would otherwise come back twice, once per batch."""
        client = make_client(affiliations_batch_size=2)
        with patch.object(client, "execute_sparql_query", side_effect=_responses([])) as execute:
            list(
                client.iterate_affiliations(
                    person_qids=["Q1", "Q2", "Q1", " Q2"], properties=["P102"]
                )
            )

        assert execute.call_count == 1
        assert "VALUES ?person { wd:Q1 wd:Q2 }" in execute.call_args.args[0]

    def test_no_person_qids_make_no_request(self, make_client):
        """An empty person set has nothing to look up."""
        client = make_client()
        with patch.object(client, "execute_sparql_query") as execute:
            records = list(client.iterate_affiliations(person_qids=[], properties=["P102"]))

        assert records == []
        execute.assert_not_called()

    def test_property_labels_reach_the_query_as_their_pids(self, make_client):
        """Mapped labels resolve to PIDs; duplicates of one property collapse."""
        client = make_client()
        with patch.object(client, "execute_sparql_query", side_effect=_responses([])) as execute:
            list(
                client.iterate_affiliations(
                    person_qids=["Q1"],
                    properties=["member_of_political_party", "employer", "P102"],
                    lang="de",
                )
            )

        query = execute.call_args.args[0]
        assert query.count("?person p:P102 ?statement") == 1
        assert query.count("?person p:P108 ?statement") == 1
        assert 'wikibase:language "de,en"' in query


class TestValidation:
    """Bad input raises before any SPARQL is built or sent."""

    @pytest.mark.parametrize("qid", ["Q1 } UNION { ?s ?p ?o", "wd:Q1", "1", ""])
    def test_a_malformed_person_qid_raises_before_any_request(self, make_client, qid: str):
        """Even a bad QID in a later batch fails the call before the first batch runs."""
        client = make_client(affiliations_batch_size=1)
        with patch.object(client, "execute_sparql_query") as execute:
            with pytest.raises(InvalidQIDError, match="Invalid QID format"):
                list(client.iterate_affiliations(person_qids=["Q1", qid], properties=["P102"]))

        execute.assert_not_called()

    @pytest.mark.parametrize("prop", ["party", "P39", 'P102" } #'])
    def test_an_unknown_property_raises_before_any_request(self, make_client, prop: str):
        """Only mapped labels and their PIDs are accepted."""
        client = make_client()
        with patch.object(client, "execute_sparql_query") as execute:
            with pytest.raises(InvalidFilterError, match="Unknown affiliation property"):
                list(client.iterate_affiliations(person_qids=["Q1"], properties=["P108", prop]))

        execute.assert_not_called()

    def test_no_properties_raise(self, make_client):
        """Asking for no affiliation property is a caller bug, not an empty result."""
        client = make_client()
        with pytest.raises(InvalidFilterError, match="properties must not be empty"):
            list(client.iterate_affiliations(person_qids=["Q1"], properties=[]))

    @pytest.mark.parametrize(
        ("person_qids", "properties", "message"),
        [
            ("Q1", ["P102"], "person_qids must be a list of strings"),
            (("Q1",), ["P102"], "person_qids must be a list of strings"),
            ([1], ["P102"], "person_qids entries must be strings"),
            (["Q1"], "P102", "properties must be a list of strings"),
            (["Q1"], [102], "properties entries must be strings"),
        ],
    )
    def test_inputs_must_be_lists_of_strings(
        self, make_client, person_qids: Any, properties: Any, message: str
    ):
        """A bare string would otherwise be iterated character by character."""
        client = make_client()
        with pytest.raises(InvalidFilterError, match=message):
            list(client.iterate_affiliations(person_qids=person_qids, properties=properties))
