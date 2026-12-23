"""SPARQL query builder for official websites and Wikipedia articles.

A consumer that looks for an entity's social accounts accepts one only when
a link ties it to the entity: the official website (P856) or a Wikipedia
article names the account, or the account points back at the website. So it
needs those links for entities it already holds, keyed by QID like the
affiliations lookup (docs/adr/0003-affiliations-query.md).

Two `UNION` branches give each row exactly one link: an entity's rows grow
with its websites plus its articles, never their product. See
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
        # Without the hint Blazegraph starts from every Wikipedia's sitelinks
        # and a 100-QID batch times out; with it, it stays a keyed lookup.
        "    hint:Prior hint:runLast true.\n"
        '    ?wiki wikibase:wikiGroup "wikipedia". }\n'
        "}"
    )
