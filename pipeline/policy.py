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
