# ADR 0003: Affiliations fetched by a VALUES-batched lookup keyed on person QIDs

## Status

Accepted (2026-11-28)

## Context

Consumers need to know which persons belong to which party (P102, member of
political party) and work for which outlet (P108, employer), with the dates of
each spell, so they can pair an organization with the persons tied to it at a
given time (klueserthan/ambizione-collector#755). The consumer already holds
the persons it cares about, as QIDs; it does not want the library to discover
persons.

Two facts about Wikidata shape the query:

- The truthy `wdt:` value of a property keeps only the best-ranked
  statements. A person whose current party membership is marked preferred
  loses every past membership under `wdt:P102`. Spells live on the full
  statement (`p:` / `ps:`), with P580 (start time) and P582 (end time) as
  qualifiers.
- A statement can carry more than one value for one qualifier, so a single
  statement can expand into several result rows.

Measured against WDQS on 2026-11-28, with the query shape below and GET
transport:

| Person QIDs in `VALUES` | GET URL | Result |
|---|---|---|
| 100 | ~2.3 KB | 200 in 0.36 s |
| 200 | ~3.7 KB | 200 in 0.34 s |

## Decision

Affiliations get their own lookup, `build_affiliations_query`, following the
pattern ADR 0002 set for social handles: a small `VALUES ?person { ... }`-keyed
query against known QIDs, never a scan.

- One `UNION` branch per requested property reads the full statement
  (`?person p:Pn ?statement. ?statement ps:Pn ?organization.`) and binds the
  PID as `?property`. Deprecated statements are excluded. Only item-valued
  organizations are kept, so an "unknown value" statement yields no record.
  `pq:P580` / `pq:P582` are `OPTIONAL`. Organization labels come from the
  label service in the requested language with an English fallback.
- `WikidataClient.iterate_affiliations(person_qids=..., properties=..., lang=...)`
  validates every input before building any query. Person QIDs must pass
  `validate_qid` (else `InvalidQIDError`). Properties resolve through
  `AFFILIATION_PROPERTY_MAPPINGS` only, as a mapping key or one of the PIDs it
  maps to (else `InvalidFilterError`). Duplicates of either are dropped, and
  `lang` is escaped as a literal.
- Person QIDs are split into batches of `affiliations_batch_size` (config
  setting and `AFFILIATIONS_BATCH_SIZE` environment variable, default 100), one
  request per batch, streamed in input order. The default keeps the GET URL
  near 2 KB, half of what measured fine above.
- Rows fold into one `AffiliationRecord` per statement. A statement with
  several start or end values becomes one spell spanning the earliest start
  and the latest end. Distinct statements stay distinct records, so a person
  who left and rejoined a party has two spells.

The lookup does not go through the entity pipeline (`_EntitySpec`). That
pipeline pages entities matching filters with keyset pagination; affiliations
are not entities, and the caller already has the keys. There is no pagination
and no `max_results`: a batch's result is bounded by its persons' statements.

## Consequences

- A call costs one request per batch of persons and nothing for an empty
  person list.
- Adding an affiliation property (for example P463, member of) means adding
  one entry to `AFFILIATION_PROPERTY_MAPPINGS`. The builder generates its
  statement branch from the PID. A property is only worth adding if its value
  is an organization and it carries P580 / P582 qualifiers.
- `AffiliationRecord.property` is the PID, not the mapping key, so stored
  records stay meaningful if the label vocabulary changes.
- Spell dates are parsed the same way as the entity records' dates
  (`datetime`, UTC). Wikidata stores a year-precision date as January 1 of
  that year. The record does not carry the precision.
