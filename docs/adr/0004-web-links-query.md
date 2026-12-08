# ADR 0004: Official websites and Wikipedia articles fetched by a third keyed query

## Status

Proposed (2026-12-08)

## Context

The ambizione collector looks for social accounts of entities that Wikidata gives no handle for.
It accepts an account only when a link ties the account to the entity: the entity's official
website or one of its Wikipedia articles names the account, or the account's profile points
back at the entity's website. A name match alone is not enough. A name search plus an LLM judge
wrote wrong-person facts for about 10% of people in the collector's enrichment stage, mostly at
high confidence.

That rule needs two things from Wikidata that this library did not return: the official website
(P856) and the Wikipedia articles about the entity. `websites` existed on both normalized records
but was never filled.

## Decision

`_fetch_page` makes a third request for every non-empty page: `build_web_links_query`, keyed by
`VALUES ?entity { ... }` on the page's QIDs like the social-handles query (ADR 0002). It has two
`UNION` branches:

- `?entity wdt:P856 ?website`
- `?wikipediaArticle schema:about ?entity; schema:isPartOf ?wiki. ?wiki wikibase:wikiGroup "wikipedia"`

Every row carries one website or one article. The rows join the social-handles rows before
`_merge_social_bindings`. Each link row therefore adds one merged row per page row and does not
multiply with the handles. The records gain `website` / `wikipedia_article` on the wiki records,
and `websites` (now filled, source `wikidata`) / `wikipedia_articles` on the normalized records.

### Why not more OPTIONALs on the social-handles query

- The edge WAF rejects some combinations of properties within one query shape (ADR 0002). The
  social-handles shape is measured safe, so it stays exactly as it is.
- An entity has one row per combination of its OPTIONAL values. Forty Wikipedia articles times
  two handles is eighty rows before the page cross-product. Two UNION branches give forty-two.

## Consequences

- A non-empty page costs three round trips instead of two.
- The query shape is new to the WAF. A live test (`pytest -m live`,
  `test_web_links_query_passes_the_live_endpoint`) must pass before this ships.
- A well-known entity can have 300+ articles. The rows stay additive, so a page of 50 such
  entities is still bounded, but it is the largest of the three responses.
