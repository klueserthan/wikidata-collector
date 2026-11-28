"""SPARQL query builder for person -> organization affiliations, keyed by person QIDs.

An affiliation is one statement of an affiliation property (P102 member of
political party, P108 employer) on a person, read as a *spell* with its
P580 / P582 qualifiers. Like the social-handles lookup, it is a small
`VALUES ?person { ... }`-keyed query against a batch of known QIDs rather than
a scan, so it stays cheap on WDQS. See docs/adr/0003-affiliations-query.md.
"""

from ..constants import AFFILIATION_PROPERTY_MAPPINGS
from ..security import escape_sparql_literal, validate_pid, validate_qid


def resolve_affiliation_property(value: str) -> str:
    """Resolve one affiliation property to its validated Wikidata PID.

    Accepts a mapping key from ``AFFILIATION_PROPERTY_MAPPINGS`` or one of the
    PIDs it maps to; surrounding whitespace is ignored. Any other PID is
    rejected: only the mapped properties are known to name an organization
    and to carry P580 / P582 spell qualifiers.

    Args:
        value: A mapping key (e.g. ``"employer"``) or a PID (e.g. ``"P108"``).

    Returns:
        The PID the property resolves to.

    Raises:
        ValueError: If the value is neither a mapping key nor a supported PID.
    """
    value = value.strip()
    if value in AFFILIATION_PROPERTY_MAPPINGS:
        return AFFILIATION_PROPERTY_MAPPINGS[value]
    if value in AFFILIATION_PROPERTY_MAPPINGS.values():
        return validate_pid(value)
    raise ValueError(
        f"Unknown affiliation property '{value}'. "
        f"Supported values: {', '.join(sorted(AFFILIATION_PROPERTY_MAPPINGS))}, "
        f"or one of the PIDs {', '.join(sorted(AFFILIATION_PROPERTY_MAPPINGS.values()))}"
    )


def build_affiliations_query(
    person_qids: list[str], properties: list[str], lang: str = "en"
) -> str:
    """Build a SPARQL query fetching affiliation statements for a batch of persons.

    Each property becomes one ``UNION`` branch reading the full statement
    (``p:`` / ``ps:``) rather than the truthy ``wdt:`` value, so past spells
    are kept alongside the current one. Deprecated statements and
    "unknown value" organizations are excluded.

    Args:
        person_qids: The batch's person QIDs (e.g. ``["Q567"]``).
        properties: PIDs to read (e.g. ``["P102", "P108"]``).
        lang: Language code for organization labels; falls back to English.

    Returns:
        SPARQL query string binding ``?statement``, ``?person``, ``?property``
        (the PID as a literal), ``?organization``, ``?organizationLabel``,
        ``?startDate`` and ``?endDate``.

    Raises:
        ValueError: If either list is empty, or any QID or PID fails validation.
    """
    if not person_qids:
        raise ValueError("person_qids must not be empty")
    if not properties:
        raise ValueError("properties must not be empty")

    values_clause = " ".join(f"wd:{validate_qid(qid)}" for qid in person_qids)
    statement_blocks = "\n  UNION\n  ".join(
        f"{{ ?person p:{pid} ?statement. ?statement ps:{pid} ?organization. "
        f'BIND("{pid}" AS ?property) }}'
        for pid in (validate_pid(pid) for pid in properties)
    )

    return (
        "SELECT ?statement ?person ?property ?organization ?organizationLabel"
        " ?startDate ?endDate WHERE {\n"
        f"  VALUES ?person {{ {values_clause} }}\n"
        f"  {statement_blocks}\n"
        "  FILTER NOT EXISTS { ?statement wikibase:rank wikibase:DeprecatedRank. }\n"
        '  FILTER(STRSTARTS(STR(?organization), "http://www.wikidata.org/entity/Q"))\n'
        "  OPTIONAL { ?statement pq:P580 ?startDate. }\n"
        "  OPTIONAL { ?statement pq:P582 ?endDate. }\n"
        f'  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{escape_sparql_literal(lang)},en". }}\n'
        "}"
    )
