# Wikidata Collector

A Python library for querying public figures and organizations from [Wikidata](https://www.wikidata.org/) via SPARQL. Returns typed, normalized Pydantic models with automatic pagination, proxy rotation, and high-level safeguards against SPARQL injection (validated QIDs, mapped filters, and date validation).

## Installation

```bash
pip install .
```

Requires Python 3.13+. Dependencies: `pydantic`, `requests`, `python-dotenv`.

## Quick Start

```python
from wikidata_collector import WikidataClient

client = WikidataClient()

# Iterate over public figures — handles pagination automatically
for figure in client.iterate_public_figures(
    birthday_from="1990-01-01",
    nationality="US",
    max_results=10,
):
    print(f"{figure.qid}: {figure.name}")
    print(f"  Born: {figure.birth_date}")
    print(f"  Countries: {', '.join(figure.countries)}")
    print(f"  Occupations: {', '.join(figure.occupations)}")

# Iterate over public organizations — `types` is required (see below)
for inst in client.iterate_public_organizations(
    types=["government_agency"],
    country="US",
    max_results=10,
):
    print(f"{inst.qid}: {inst.name}")
    print(f"  Countries: {', '.join(inst.countries)}")
    print(f"  Types: {', '.join(inst.types)}")
    print(f"  Parent organizations: {', '.join(inst.parent_organizations)}")  # QIDs
```

## API Overview

### High-Level Iterators (Recommended)

These handle pagination automatically and yield normalized Pydantic model objects one at a time.

#### `client.iterate_public_figures(...)`

```python
for figure in client.iterate_public_figures(
    birthday_from="1990-01-01",  # Optional: ISO date string
    birthday_to="2000-12-31",  # Optional: ISO date string
    nationality="Germany",  # Optional: country name, ISO code, or QID
    occupations=["writer"],  # Optional: list of occupation keys or QIDs
    gender="female",  # Optional: "male", "female", "other", or a QID
    max_results=100,  # Optional: stop after N results
    lang="en",  # Optional: language for labels (default: "en")
):
    ...  # figure is a PublicFigureNormalizedRecord
```

Supported nationality values: country names (`"Germany"`, `"United States"`), ISO codes (`"US"`, `"UK"`), or QIDs (`"Q30"`). See `constants.py` for the full mapping.

#### `client.iterate_public_organizations(...)`

```python
for inst in client.iterate_public_organizations(
    types=["government_agency"],  # Required: at least one type key or QID
    country="US",  # Optional: country name, ISO code, or QID
    max_results=100,  # Optional: stop after N results
    lang="en",  # Optional: language for labels (default: "en")
):
    ...  # inst is a PublicOrganizationNormalizedRecord
```

`types` is **required** — Wikidata has no bounded "organization" umbrella
class an unfiltered scan can complete without timing out on WDQS, so the
library refuses to build that query. Multiple type values are combined with
**OR** semantics via a single `VALUES` clause plus a `wdt:P31/wdt:P279*`
subclass-closure triple — passing `types=["newspaper", "parliament"]` matches
organizations that are (or are a subclass of) *either* class, e.g. "daily
newspaper" matches under `newspaper` through the closure. See
[`docs/adr/0001-organization-query-design.md`](docs/adr/0001-organization-query-design.md)
for the live-benchmarked reasoning behind these constraints, including how
`iterate_public_organizations` handles multiple types (one query stream per
type, de-duplicated) versus `get_public_organizations` (one combined query).

Supported type keys (15 total): `political_party`, `government_agency`, `municipality`, `media_outlet`, `ngo`, `ministry`, `parliament`, `legislature`, `newspaper`, `broadcaster`, `news_agency`, `international_organization`, `court`, `university`, `trade_union`. Or pass QIDs directly (e.g., `"Q327333"`). See `constants.py` (`ORGANIZATION_TYPE_MAPPINGS`) for the full mapping.

#### `client.iterate_affiliations(...)`

```python
for spell in client.iterate_affiliations(
    person_qids=["Q567", "Q61053"],  # Required: person QIDs you already hold
    properties=["member_of_political_party", "employer"],  # Required: keys or "P102"/"P108"
    lang="en",  # Optional: language for organization labels (default: "en")
):
    print(spell.person_qid, spell.property, spell.organization_qid, spell.start_date)
```

Yields one `AffiliationRecord` per spell: a person who left and rejoined a
party gets two records. Person QIDs are looked up in batches of
`affiliations_batch_size` (default 100), one SPARQL request per batch. Every
QID and property is validated before any query is built; an unknown property
raises `InvalidFilterError`, a malformed QID `InvalidQIDError`. See
[`docs/adr/0003-affiliations-query.md`](docs/adr/0003-affiliations-query.md).

#### `client.iterate_web_links(...)`

```python
for link in client.iterate_web_links(qids=["Q42", "Q49762"]):  # persons or organizations
    print(link.qid, link.kind, link.url)  # kind: "website" or "wikipedia_article"
```

Yields one `WebLinkRecord` per distinct link: each official website (P856) and
the URL of each Wikipedia article about the entity, in every language. QIDs are
looked up in batches of `web_links_batch_size` (default 100), one SPARQL request
per batch; a malformed QID raises `InvalidQIDError` before any request. See
[`docs/adr/0004-web-links-query.md`](docs/adr/0004-web-links-query.md).

### Low-Level Page Methods

For manual pagination control. Return `(List[NormalizedRecord], proxy_used_str)`.

#### `client.get_public_figures(...)`

```python
figures, proxy = client.get_public_figures(
    birthday_from="1990-01-01",  # Optional
    birthday_to="2000-12-31",  # Optional
    nationality="Q30",  # Optional: country name, ISO code, or QID
    occupations=["politician"],  # Optional: list of occupation keys or QIDs
    lang="en",  # Optional
    limit=15,  # Optional: page size (default: 15)
    cursor=0,  # Optional: OFFSET pagination
    after_qid="Q12345",  # Optional: keyset pagination (preferred)
)
```

Supported occupation keys: `politician`, `actor`, `musician`, `writer`, `journalist`, `scientist`, `athlete`, and many more. See `constants.py` for the full mapping.

#### `client.get_public_organizations(...)`

```python
organizations, proxy = client.get_public_organizations(
    types=["Q327333"],  # Required: list of type QIDs or mapped keys
    country="Q30",  # Optional
    lang="en",  # Optional
    limit=15,  # Optional
    cursor=0,  # Optional
    after_qid=None,  # Optional
)
```

`types` is required here too (see above); multiple values are OR-ed together
in a single query — `get_public_organizations` never decomposes into multiple
streams the way `iterate_public_organizations` does.

### Raw SPARQL Execution

```python
result_dict, proxy = client.execute_sparql_query("SELECT ?item WHERE { ... }")
```

## Data Models

All query methods return Pydantic models. Key fields:

### `PublicFigureNormalizedRecord`

| Field | Type | Description |
|-------|------|-------------|
| `qid` | `str` | Wikidata QID (e.g., `"Q42"`) |
| `name` | `str` | Label in requested language |
| `description` | `Optional[str]` | Entity description |
| `birth_date` | `Optional[datetime]` | Date of birth |
| `death_date` | `Optional[datetime]` | Date of death |
| `gender` | `Optional[str]` | Gender label |
| `image` | `Optional[str]` | Image URL |
| `countries` | `List[str]` | Nationality labels |
| `occupations` | `List[str]` | Occupation labels |
| `accounts` | `List[AccountEntry]` | Social media accounts |
| `websites` | `List[WebsiteEntry]` | Associated websites |

### `PublicOrganizationNormalizedRecord`

| Field | Type | Description |
|-------|------|-------------|
| `qid` | `str` | Wikidata QID |
| `name` | `str` | Label in requested language |
| `description` | `Optional[str]` | Entity description |
| `founded_date` | `Optional[datetime]` | Date founded |
| `dissolved_date` | `Optional[datetime]` | Date dissolved |
| `image` | `Optional[str]` | Image URL |
| `countries` | `List[str]` | Country labels |
| `types` | `List[str]` | Organization type labels |
| `parent_organizations` | `List[str]` | Parent organization QIDs from P749 (parent organization) and P361 (part of), de-duplicated; empty when none |
| `accounts` | `List[AccountEntry]` | Social media accounts |
| `websites` | `List[WebsiteEntry]` | Associated websites |

### `AffiliationRecord`

| Field | Type | Description |
|-------|------|-------------|
| `person_qid` | `str` | Person QID |
| `organization_qid` | `str` | Organization QID |
| `organization_label` | `str` | Organization label in requested language |
| `property` | `str` | Affiliation property PID (`"P102"` or `"P108"`) |
| `start_date` | `Optional[datetime]` | Spell start (P580), `None` if absent |
| `end_date` | `Optional[datetime]` | Spell end (P582), `None` if absent |

### `WebLinkRecord`

| Field | Type | Description |
|-------|------|-------------|
| `qid` | `str` | Entity QID (person or organization) |
| `kind` | `"website"` or `"wikipedia_article"` | Official website (P856) or a Wikipedia article |
| `url` | `str` | The link |

Both entity models have a `.generate_pretty_string()` method for human-readable output and a `.id` property alias for `.qid`.

**Data aggregation**: SPARQL returns one row per multi-valued field (each occupation, country, etc. produces a separate row). The library automatically groups rows by QID and merges multi-valued fields into lists.

## Configuration

Every numeric setting resolves in this order: explicit constructor argument >
environment variable > documented default. Passing an argument always wins,
even if the matching environment variable is also set.

### Environment Variables

```bash
CONTACT_EMAIL="you@example.com"       # User-Agent contact (recommended by Wikidata)
PROXY_LIST="http://p1:8080,http://p2:8080"  # Comma-separated proxy URLs
SPARQL_TIMEOUT_SECONDS=60             # Request timeout (default: 60)
MAX_RETRIES=3                         # Retry attempts (default: 3)
PROXY_COOLDOWN_SECONDS=300            # Failed proxy cooldown (default: 300)
DEFAULT_LIMIT=15                      # Page size for iterators (default: 15)
AFFILIATIONS_BATCH_SIZE=100           # Person QIDs per affiliations query (default: 100)
WEB_LINKS_BATCH_SIZE=100              # QIDs per web-links query (default: 100)
```

### Programmatic

```python
from wikidata_collector.config import WikidataCollectorConfig

config = WikidataCollectorConfig(
    contact_email="you@example.com",
    proxy_list=["http://proxy:8080"],
    sparql_timeout_seconds=60,
    max_retries=3,
    proxy_cooldown_seconds=300,
    default_limit=15,
)
client = WikidataClient(config)
```

## Pagination

### Keyset Pagination (Recommended)

The iterator APIs use keyset pagination automatically — no manual work needed. For manual control with the low-level `get_*` methods:

```python
# First page
figures, _ = client.get_public_figures(nationality="Q30", limit=15)

# Next page — use last QID as cursor
figures, _ = client.get_public_figures(nationality="Q30", limit=15, after_qid=figures[-1].qid)
```

### OFFSET Pagination (Fallback)

```python
page1, _ = client.get_public_figures(nationality="Q30", limit=15, cursor=0)
page2, _ = client.get_public_figures(nationality="Q30", limit=15, cursor=15)
```

Keyset pagination is more reliable — OFFSET can drift when data changes between requests.

## Error Handling

```python
from wikidata_collector.exceptions import (
    WikidataCollectorError,  # Base exception
    InvalidQIDError,  # Malformed QID
    InvalidFilterError,  # Bad filter params (dates, max_results)
    QueryExecutionError,  # SPARQL query failed after retries, or a non-retryable 4xx (e.g. 400/403)
    ProxyMisconfigurationError,  # All proxies failed
    UpstreamUnavailableError,  # Wikidata returned 502/503/504
    EntityNotFoundError,  # Entity not found
)
```

## Security

Query builders validate QIDs (`Q` + digits only) and only interpolate mapped, typed parameters; high-level APIs validate date formats. Proxy URLs are checked against localhost and common private IP ranges to reduce SSRF risk, but this should not be relied on as complete SSRF prevention.

```python
from wikidata_collector.security import validate_qid, escape_sparql_literal

validate_qid("Q42")  # OK
validate_qid("Q42; DROP")  # Raises ValueError
escape_sparql_literal('test" inject')  # Returns: 'test\" inject'
```

## Structured Logging

The library uses Python's `logging` module under the `wikidata_collector` namespace. Enable it to see query execution details:

```python
import logging

logging.basicConfig(level=logging.INFO)
```

Log events include structured `extra` fields:
- **Query execution**: `query_type`, `page`, `raw_count`, `unique_qid_count`, `latency_ms`, `proxy_used`
- **Retries**: `event="retry"`, `attempt`, `max_retries`, `reason`, `wait_time_seconds`
- **Failures**: `event="query_failure"`, `error_category`, `error_message`, `attempts`
- **Iteration lifecycle**: `event="iteration_started"`, `event="iteration_completed"`, `result_count`, `duration_ms`

## Performance Notes

- Default page size is 15 entities — tuned for Wikidata Query Service timeouts (~60s)
- Use QIDs instead of labels for faster queries (avoids SPARQL label joins)
- The iterator API uses keyset pagination, which is more efficient than OFFSET
- Typical latency: 1–3 seconds per page for simple queries

## Project Structure

```
wikidata_collector/
├── __init__.py              # Public exports
├── client.py                # WikidataClient (queries, iterators, pagination)
├── config.py                # WikidataCollectorConfig
├── models.py                # Pydantic models (WikiRecord + NormalizedRecord)
├── exceptions.py            # Exception hierarchy
├── constants.py             # Country, profession, organization type mappings
├── security.py              # QID validation, SPARQL literal escaping
├── proxy.py                 # Proxy rotation with failure detection
└── query_builders/
    ├── affiliations_query_builder.py
    ├── figures_query_builder.py
    ├── organizations_query_builder.py
    └── social_handles_query_builder.py
```

## Development

```bash
# Install dev dependencies
pip install -e ".[dev]"

# Run tests
pytest

# Run with coverage
pytest --cov=wikidata_collector --cov-report=html

# Lint
ruff check .

# Type check
pyright
```

## License

MIT
