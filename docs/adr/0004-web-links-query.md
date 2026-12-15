# ADR 0004: Official websites and Wikipedia articles by a VALUES-batched lookup

## Status

Accepted (2026-12-08). The query shape passed the live endpoint on GET in under 2 s.

## Context

The ambizione collector looks for social accounts of entities that Wikidata gives no handle for.
It accepts an account only when a link ties the account to the entity: the entity's official
website or one of its Wikipedia articles names the account, or the account's profile points
back at the entity's website. A name match alone is not enough. A name search plus an LLM judge
wrote wrong-person facts for about 10% of people in the collector's enrichment stage.

The consumer already holds the entities it cares about, persons and organizations, as QIDs.
Most were ingested long ago, so links that arrive only with a fresh ingest page would never
reach them.

## Decision

A lookup keyed on QIDs, following ADR 0003. `WikidataClient.iterate_web_links(qids=...)` yields
one `WebLinkRecord(qid, kind, url)` per distinct link. `build_web_links_query` is a
`VALUES ?entity { ... }`-keyed query with two `UNION` branches:

- `?entity wdt:P856 ?website` (kind `website`)
- `?wikipediaArticle schema:about ?entity; schema:isPartOf ?wiki. ?wiki wikibase:wikiGroup "wikipedia"`
  (kind `wikipedia_article`, every language), with `hint:Prior hint:runLast true` after
  `schema:isPartOf`. Without it Blazegraph joins every Wikipedia's sitelinks before the
  `VALUES` list: 20 QIDs took 30 s and a batch of 100 timed out (measured 2026-12-15); with
  it, 100 QIDs answer in about 6 s.

Every row carries exactly one link, so an entity's rows grow with websites plus articles, never
their product. QIDs are validated before any query, de-duplicated, and sent in batches of
`web_links_batch_size` (default 100, `WEB_LINKS_BATCH_SIZE`).

### Rejected: a third request per entity page

An earlier draft of this change added the query to `_fetch_page` and filled the normalized
records' `websites`. That costs a request on every page for consumers that do not want links, and
it reaches only entities ingested from then on. A QID-keyed lookup serves both new and existing
entities. `websites` on the normalized records stays unfilled, as before.

## Consequences

- A well-known entity can have 300+ articles. The rows stay additive, and a batch of 100 is
  bounded, but this is the largest response per QID of the keyed lookups.
- A new query shape against the edge WAF is guarded by a live test
  (`test_iterate_web_links_live_endpoint`).
