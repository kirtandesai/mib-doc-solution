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
