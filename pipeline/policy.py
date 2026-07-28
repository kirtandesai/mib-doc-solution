"""MIB adjudication policy knowledge.

Two provenance tiers, kept separate on purpose:
- PUBLIC_*: stated verbatim in the public FIELD_MANUAL.md.
- LEARNED_*: inferred from data/train_labels.csv, which the challenge
  explicitly invites ("some exceptions must be inferred from labeled
  examples"). Each entry documents the supporting evidence so it can be
  re-verified when the pipeline changes.
"""

PUBLIC_REVOKED_SPONSORS = {"SPN-0007", "SPN-0139", "SPN-4040"}

# TRAPPIST-1e: 32/32 train cases carry planetary_embargo; Eris Relay: 18/18.
# Adjudicator notes confirm the mechanism ("Embargo home world: ...").
# Other worlds show only case-specific embargo stamps, so they are NOT listed.
LEARNED_EMBARGO_WORLDS = {"trappist-1e", "eris relay"}

VISA_CLASSES = {"XW-1", "XW-2", "DIP-1", "MED-3", "TRANSIT-7"}

# FIELD_MANUAL.md: applications are stale past 180 days; labels confirm
# stale non-DIP cases are DENIED (36/36) with DIP-1 exempt (13/16 approved).
STALE_DAYS = 180

# Adjudicator-note Reason lines are templated, and each template maps to
# its Finding near-deterministically on train (e.g. "clean or
# exception-qualified" 39/39 APPROVED, "denial supported" 19/19 DENIED,
# "ambiguous packet" 5/5 DENIED). When the Finding word itself is
# destroyed but the Reason survives, the template decides.
REASON_DECISIONS = [
    ("clean or exception qualified packet", "APPROVED"),
    ("approval supported by surviving visible evidence", "APPROVED"),
    ("review only risk flag present", "NEEDS_REVIEW"),
    ("packet contains damaged or contradictory visible evidence", "NEEDS_REVIEW"),
    ("arrival date missing from trusted visible evidence", "NEEDS_REVIEW"),
    ("fee status unknown", "NEEDS_REVIEW"),
    ("disqualifying risk flag", "DENIED"),
    ("denial supported by damaged registry evidence", "DENIED"),
    ("transit class cannot authorize declared purpose", "DENIED"),
    ("embargo home world", "DENIED"),
    ("revoked sponsor", "DENIED"),
    ("mandatory fee unpaid", "DENIED"),
    ("ambiguous packet", "DENIED"),
]

# Closed vocabularies observed across the 1,000 public training labels.
# Used to snap OCR noise to the nearest known value ("Bamard-c" ->
# "Barnard-c"). Unseen values that are format-plausible are still accepted
# verbatim, so novel private-test values degrade gracefully instead of
# being forced into this list.
LEARNED_SPECIES = [
    "ALPHA_DRACONIAN", "ANDROMEDAN", "AQUARIAN_MANTIS", "ARCTURIAN",
    "CENTAURI_SYNTH", "JOVIAN_GASFORM", "KAIJU_MICRO", "LUNA_SECURID",
    "ORION_GRAYS", "SIRIUS_AVIAN", "TRIANGULAN", "VENUSIAN_MYCELIAL",
]
LEARNED_WORLDS = [
    "Barnard-c", "Eris Relay", "Europa Station", "Gliese-581g",
    "Kepler-186f", "Luyten-b", "Mars Dome-7", "Proxima-b",
    "Sirius Outpost", "TRAPPIST-1e", "Titan Freeport", "Wolf-1061c",
    "Zeta Reticuli",
]
LEARNED_PURPOSES = [
    "archive audit", "cultural exchange", "diplomatic", "field repair",
    "medical consult", "reactor maintenance", "research", "transit",
    "translation", "xenobotany",
]


# Applicant-name morphology, verified on train: exactly 144 distinct name
# words = 12 prefixes x 12 suffixes, fully saturated (144/144 combinations
# appear). Closed AND complete, so snapping cannot be beaten by an unseen
# name; even novel private-set combinations decompose into these morphemes.
NAME_PREFIXES = ["Ari", "Ixo", "Lu", "Mira", "Nex", "Ori", "Qor", "Sol", "Tek", "Vee", "Xan", "Za"]
NAME_SUFFIXES = ["dane", "ix", "kesh", "mora", "nax", "quell", "rix", "tari", "ul", "vara", "voss", "zarn"]
NAME_WORDS = [p + s for p in NAME_PREFIXES for s in NAME_SUFFIXES]
