"""Constants for the Wikidata Retriever module."""

# Supported gender mappings (P21 = sex or gender)
# "other" is a sentinel that triggers FILTER NOT EXISTS logic (not male AND not female),
# covering non-binary genders as well as entities with no gender claim.
GENDER_MAPPINGS = {
    "male": "Q6581097",
    "female": "Q6581072",
    "other": "other",
}

# Supported organization type mappings.
# Keys are the public `types` vocabulary (see CONTEXT.md). Subclass closure
# (P279*) is applied at query time, so each key maps to the most precise
# umbrella class rather than an exhaustive leaf list; raw QIDs are also
# accepted directly by the builder.
ORGANIZATION_TYPE_MAPPINGS = {
    "political_party": "Q7278",  # political party
    "government_agency": "Q327333",  # government agency
    "municipality": "Q15284",  # municipality
    "media_outlet": "Q1193236",  # news media
    "ngo": "Q79913",  # non-governmental organization
    "ministry": "Q192350",  # ministry
    "parliament": "Q35749",  # parliament
    "legislature": "Q11204",  # legislature
    "newspaper": "Q11032",  # newspaper
    "broadcaster": "Q15265344",  # broadcaster
    "news_agency": "Q192283",  # news agency
    "international_organization": "Q484652",  # international organization
    "court": "Q41487",  # court
    "university": "Q3918",  # university
    "trade_union": "Q178790",  # labor union
}

# TODO: Verify and select
# Supported country mappings
COUNTRY_MAPPINGS = {
    "Germany": "Q183",
    "United States": "Q30",
    "US": "Q30",
    "USA": "Q30",
    "France": "Q142",
    "United Kingdom": "Q145",
    "UK": "Q145",
    "Spain": "Q29",
    "Italy": "Q38",
    "Canada": "Q16",
    "Australia": "Q408",
    "Japan": "Q17",
    "China": "Q148",
    "India": "Q668",
    "Brazil": "Q155",
    "Mexico": "Q96",
    "Russia": "Q159",
    "South Korea": "Q884",
    "Netherlands": "Q55",
    "Switzerland": "Q39",
    "Sweden": "Q34",
    "Norway": "Q20",
    "Denmark": "Q35",
    "Austria": "Q40",
    "Belgium": "Q31",
    "Poland": "Q36",
    "Portugal": "Q45",
    "Greece": "Q41",
    "Ireland": "Q27",
    "New Zealand": "Q664",
    "Argentina": "Q414",
    "Chile": "Q298",
    "Colombia": "Q739",
    "South Africa": "Q258",
}

# TODO: Verify and select
# Supported profession mappings
PROFESSION_MAPPINGS = {
    "politician": "Q82955",
    "actor": "Q33999",
    "actress": "Q33999",
    "musician": "Q639669",
    "singer": "Q177220",
    "writer": "Q36180",
    "author": "Q482980",
    "journalist": "Q1930187",
    "scientist": "Q901",
    "researcher": "Q1650915",
    "athlete": "Q2066131",
    "footballer": "Q937857",
    "basketball player": "Q3665646",
    "tennis player": "Q10833314",
    "director": "Q2526255",
    "film director": "Q2526255",
    "producer": "Q3282637",
    "entrepreneur": "Q131524",
    "businessperson": "Q43845",
    "artist": "Q483501",
    "painter": "Q1028181",
    "sculptor": "Q1281618",
    "photographer": "Q33231",
    "composer": "Q36834",
    "architect": "Q42973",
    "engineer": "Q81096",
    "lawyer": "Q40348",
    "physician": "Q39631",
    "doctor": "Q39631",
    "teacher": "Q37226",
    "professor": "Q121594",
    "chef": "Q3499072",
    "model": "Q4610556",
    "fashion model": "Q4610556",
}

# Social-media handle properties, fetched by the second, WAF-safe query
# (docs/adr/0002-social-handles-second-query.md). Keys must equal
# `SOCIAL_MEDIA_PLATFORMS` in models.py; each key names the outer-query
# variable as f"{platform}Handle", which `from_wikidata` reads.
SOCIAL_HANDLE_PROPERTIES = {
    "instagram": "P2003",
    "twitter": "P2002",
    "facebook": "P2013",
    "youtube": "P2397",
    "tiktok": "P7085",
}

# Official website (P856), fetched with Wikipedia articles by the keyed
# web-links query (docs/adr/0004-web-links-query.md).
OFFICIAL_WEBSITE_PROPERTY = "P856"

# Supported affiliation properties (person -> organization statements read as
# spells with P580 / P582 qualifiers). Keys are the public `properties`
# vocabulary (see CONTEXT.md); the mapped PIDs are also accepted directly, and
# no other PID is. See docs/adr/0003-affiliations-query.md.
AFFILIATION_PROPERTY_MAPPINGS = {
    "member_of_political_party": "P102",
    "employer": "P108",
}
