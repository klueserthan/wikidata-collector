"""SPARQL query builder for official websites and Wikipedia articles.

Discovery downstream decides whether a social account belongs to an entity
by a link between the two: the entity's official website (P856) or one of its
Wikipedia articles names the account, or the account's profile points back at
that website. Those links have to come from Wikidata alongside the handles.

They are a separate, `VALUES`-keyed query rather than more `OPTIONAL`s on the
social-handles query for two reasons. Wikidata's edge WAF rejects some
combinations of properties in one query shape
(docs/adr/0002-social-handles-second-query.md), so the measured-safe
social-handles shape is left as it is. And an entity has one row per
combination of its OPTIONAL values: dozens of Wikipedia articles times its
handles would multiply rows, while two `UNION` branches only add them. See
docs/adr/0004-web-links-query.md.
"""

from typing import List

from ..constants import OFFICIAL_WEBSITE_PROPERTY
from ..security import validate_qid


def build_web_links_query(qids: List[str]) -> str:
    """Build a SPARQL query fetching official websites and Wikipedia articles.

    Args:
        qids: The page's entity QIDs (e.g. ``["Q42", "Q1"]``). Order does not
            matter: results are merged back onto the page bindings by QID.

    Returns:
        SPARQL query string binding ``?entity`` and, per row, either
        ``?website`` (one P856 value) or ``?wikipediaArticle`` (the URL of one
        Wikipedia article about the entity, any language).

    Raises:
        ValueError: If ``qids`` is empty, or if any QID fails validation.
    """
    if not qids:
        raise ValueError("qids must not be empty")

    validated_qids = [validate_qid(qid) for qid in qids]
    # ponytail: unchunked VALUES list, sized by the caller's page limit, as in
    # build_social_handles_query.
    values_clause = " ".join(f"wd:{qid}" for qid in validated_qids)

    return (
        "SELECT ?entity ?website ?wikipediaArticle WHERE {\n"
        f"  VALUES ?entity {{ {values_clause} }}\n"
        f"  {{ ?entity wdt:{OFFICIAL_WEBSITE_PROPERTY} ?website. }}\n"
        "  UNION\n"
        "  { ?wikipediaArticle schema:about ?entity; schema:isPartOf ?wiki.\n"
        '    ?wiki wikibase:wikiGroup "wikipedia". }\n'
        "}"
    )
