"""Unit tests for the affiliations query builder (docs/adr/0003-affiliations-query.md)."""

import pytest

from wikidata_collector.query_builders.affiliations_query_builder import (
    build_affiliations_query,
    resolve_affiliation_property,
)


class TestBuildAffiliationsQuery:
    """`build_affiliations_query` keys one lookup on a batch of person QIDs."""

    def test_person_qids_appear_in_the_values_clause(self):
        """Every person QID is rendered as `wd:Qn` inside `VALUES ?person { }`."""
        query = build_affiliations_query(["Q567", "Q2"], ["P102"])

        assert "VALUES ?person { wd:Q567 wd:Q2 }" in query

    def test_each_property_gets_its_own_statement_block_binding_the_property(self):
        """One UNION branch per property reads the full statement (`p:`/`ps:`),
        not the truthy `wdt:` value, so past spells are not dropped."""
        query = build_affiliations_query(["Q567"], ["P102", "P108"])

        assert (
            '{ ?person p:P102 ?statement. ?statement ps:P102 ?organization. BIND("P102" AS ?property) }'
            in query
        )
        assert (
            '{ ?person p:P108 ?statement. ?statement ps:P108 ?organization. BIND("P108" AS ?property) }'
            in query
        )
        assert "UNION" in query
        assert "wdt:" not in query

    def test_a_single_property_emits_no_union(self):
        """With one property there is nothing to union."""
        query = build_affiliations_query(["Q567"], ["P108"])

        assert "UNION" not in query

    def test_start_and_end_qualifiers_are_optional(self):
        """A spell without P580 or P582 must still come back."""
        query = build_affiliations_query(["Q567"], ["P102"])

        assert "OPTIONAL { ?statement pq:P580 ?startDate. }" in query
        assert "OPTIONAL { ?statement pq:P582 ?endDate. }" in query

    def test_deprecated_statements_are_excluded(self):
        """Deprecated-rank statements are known-wrong claims, not spells."""
        query = build_affiliations_query(["Q567"], ["P102"])

        assert "FILTER NOT EXISTS { ?statement wikibase:rank wikibase:DeprecatedRank. }" in query

    def test_only_item_valued_organizations_are_kept(self):
        """An "unknown value" statement has no organization QID to report."""
        query = build_affiliations_query(["Q567"], ["P102"])

        assert 'FILTER(STRSTARTS(STR(?organization), "http://www.wikidata.org/entity/Q"))' in query

    def test_organization_labels_use_the_requested_language_with_english_fallback(self):
        """Labels come from the label service, like the page queries."""
        query = build_affiliations_query(["Q567"], ["P102"], lang="de")

        assert 'SERVICE wikibase:label { bd:serviceParam wikibase:language "de,en". }' in query
        assert "?organizationLabel" in query.splitlines()[0]

    def test_empty_person_qids_raise(self):
        """There is nothing to key the VALUES clause on."""
        with pytest.raises(ValueError, match="person_qids must not be empty"):
            build_affiliations_query([], ["P102"])

    def test_empty_properties_raise(self):
        """A query with no statement block would match nothing."""
        with pytest.raises(ValueError, match="properties must not be empty"):
            build_affiliations_query(["Q567"], [])


class TestAffiliationsQueryInjectionPrevention:
    """Nothing reaches the query without passing `validate_qid` / `validate_pid`."""

    @pytest.mark.parametrize("qid", ["Q567 } UNION { ?s ?p ?o", "wd:Q567", "567", ""])
    def test_malformed_person_qid_is_rejected(self, qid: str):
        """A person QID must match `^Q\\d+$`."""
        with pytest.raises(ValueError, match="Invalid QID format"):
            build_affiliations_query(["Q1", qid], ["P102"])

    @pytest.mark.parametrize("pid", ['P102" } #', "p:P102", "102", "Q102"])
    def test_malformed_property_is_rejected(self, pid: str):
        """A property must match `^P\\d+$`."""
        with pytest.raises(ValueError, match="Invalid PID format"):
            build_affiliations_query(["Q1"], ["P108", pid])

    def test_label_language_is_escaped_as_a_literal(self):
        """`lang` lands inside a string literal; a quote cannot close it."""
        query = build_affiliations_query(["Q1"], ["P102"], lang='en". } ?s ?p ?o { "')

        assert 'wikibase:language "en\\". } ?s ?p ?o { \\",en"' in query


class TestResolveAffiliationProperty:
    """Property labels resolve only through `AFFILIATION_PROPERTY_MAPPINGS`."""

    @pytest.mark.parametrize(
        ("value", "pid"),
        [
            ("member_of_political_party", "P102"),
            ("employer", "P108"),
            ("P102", "P102"),
            (" P108 ", "P108"),
            (" employer", "P108"),
        ],
    )
    def test_mapped_labels_and_their_pids_resolve(self, value: str, pid: str):
        """A mapping key or one of the mapped PIDs resolves to the PID."""
        assert resolve_affiliation_property(value) == pid

    @pytest.mark.parametrize("value", ["party", "P39", "P463", 'employer" } #', ""])
    def test_anything_else_is_rejected(self, value: str):
        """Unknown labels and unsupported PIDs raise and name the supported values."""
        with pytest.raises(ValueError, match="Unknown affiliation property") as exc_info:
            resolve_affiliation_property(value)

        assert "member_of_political_party" in str(exc_info.value)
        assert "P108" in str(exc_info.value)
