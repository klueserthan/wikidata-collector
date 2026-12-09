"""Unit tests for `WikidataClient.iterate_web_links` (docs/adr/0004-web-links-query.md).

Driven through the public iterator with `execute_sparql_query` faked: QIDs go
in, SPARQL text and `WebLinkRecord`s come out.
"""

from typing import Any, Dict, List
from unittest.mock import patch

import pytest

from tests.conftest import sparql_response
from wikidata_collector import InvalidFilterError, InvalidQIDError, WebLinkRecord

ENTITY = "http://www.wikidata.org/entity/"


def _responses(*pages: List[Dict[str, Any]]) -> List[Any]:
    """Wrap binding lists in the (response, proxy) shape `execute_sparql_query` returns."""
    return [(sparql_response(bindings), "direct") for bindings in pages]


def _website(qid: str, url: str) -> Dict[str, Any]:
    """One web-links row carrying an official website."""
    return {"entity": {"value": f"{ENTITY}{qid}"}, "website": {"value": url}}


def _article(qid: str, url: str) -> Dict[str, Any]:
    """One web-links row carrying a Wikipedia article."""
    return {"entity": {"value": f"{ENTITY}{qid}"}, "wikipediaArticle": {"value": url}}


class TestRecords:
    """One record per distinct link."""

    def test_rows_become_website_and_article_records(self, make_client):
        """Each row's bound variable decides the record's kind."""
        client = make_client()
        rows = [
            _website("Q42", "https://douglasadams.com/"),
            _article("Q42", "https://en.wikipedia.org/wiki/Douglas_Adams"),
        ]
        with patch.object(client, "execute_sparql_query", side_effect=_responses(rows)):
            records = list(client.iterate_web_links(qids=["Q42"]))

        assert records == [
            WebLinkRecord(qid="Q42", kind="website", url="https://douglasadams.com/"),
            WebLinkRecord(
                qid="Q42",
                kind="wikipedia_article",
                url="https://en.wikipedia.org/wiki/Douglas_Adams",
            ),
        ]

    def test_a_repeated_row_yields_one_record(self, make_client):
        """WDQS can return the same link twice; consumers get it once."""
        client = make_client()
        rows = [_website("Q42", "https://a.org/"), _website("Q42", "https://a.org/")]
        with patch.object(client, "execute_sparql_query", side_effect=_responses(rows)):
            records = list(client.iterate_web_links(qids=["Q42"]))

        assert len(records) == 1

    def test_a_row_with_neither_link_raises(self, make_client):
        """A row outside the query's contract is a bug upstream, not data."""
        client = make_client()
        rows = [{"entity": {"value": f"{ENTITY}Q42"}}]
        with patch.object(client, "execute_sparql_query", side_effect=_responses(rows)):
            with pytest.raises(KeyError, match="Q42"):
                list(client.iterate_web_links(qids=["Q42"]))


class TestBatching:
    """QIDs are split into VALUES batches of `web_links_batch_size`."""

    def test_qids_are_split_into_batches_of_the_configured_size(self, make_client):
        """Three QIDs at batch size two make two requests, in input order."""
        client = make_client(web_links_batch_size=2)
        with patch.object(
            client, "execute_sparql_query", side_effect=_responses([], [])
        ) as execute:
            list(client.iterate_web_links(qids=["Q1", "Q2", "Q3"]))

        values_lines = [
            next(line for line in call.args[0].splitlines() if "VALUES ?entity" in line)
            for call in execute.call_args_list
        ]
        assert values_lines == ["  VALUES ?entity { wd:Q1 wd:Q2 }", "  VALUES ?entity { wd:Q3 }"]

    def test_duplicate_qids_are_queried_once(self, make_client):
        """A repeated QID, even padded, is looked up once."""
        client = make_client()
        with patch.object(client, "execute_sparql_query", side_effect=_responses([])) as execute:
            list(client.iterate_web_links(qids=["Q1", " Q1", "Q2"]))

        assert execute.call_count == 1
        assert "VALUES ?entity { wd:Q1 wd:Q2 }" in execute.call_args.args[0]

    def test_no_qids_make_no_request(self, make_client):
        """An empty set has nothing to look up."""
        client = make_client()
        with patch.object(client, "execute_sparql_query") as execute:
            assert list(client.iterate_web_links(qids=[])) == []

        execute.assert_not_called()


class TestValidation:
    """Bad input fails before any request."""

    @pytest.mark.parametrize("qid", ["42", "Q42 }", "LOCAL:1"])
    def test_a_malformed_qid_raises_before_any_request(self, make_client, qid: str):
        """Only well-formed QIDs reach SPARQL."""
        client = make_client()
        with patch.object(client, "execute_sparql_query") as execute:
            with pytest.raises(InvalidQIDError):
                list(client.iterate_web_links(qids=["Q1", qid]))

        execute.assert_not_called()

    @pytest.mark.parametrize("qids", ["Q42", ["Q42", 7], None])
    def test_qids_must_be_a_list_of_strings(self, make_client, qids: Any):
        """A bare string would be iterated character by character."""
        client = make_client()
        with pytest.raises(InvalidFilterError):
            list(client.iterate_web_links(qids=qids))
