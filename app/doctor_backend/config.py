"""Every tunable number for the plan flow. The table in the issue pack's AGENTS.md is the source.

Values marked TEAM DECIDES are placeholders. Change them here only.
"""

WARD_AVERAGE_RISK = 0.025            # 130 lows in 5,192 stays
EXTRA_CHECK_CUTOFF = 0.05            # TEAM DECIDES. Risk at or above this is tier "high"
MAX_EXTRA_CHECKS_PER_NIGHT = 2       # TEAM DECIDES. Cap per patient
EXTRA_CHECK_TIMES = ["23:30", "02:30"]  # Placeholder until the hour-of-first-low histogram (M5)
MINUTES_PER_CHECK = 5                # TEAM DECIDES
SPARE_MINUTES_PER_NURSE = 20         # TEAM DECIDES
INSULIN_REDUCE_RANGE = (0.20, 0.50)  # Placeholder. Needs a citable source or a mentor's answer
ESCALATE_AFTER_MINUTES = 5           # TEAM DECIDES. Hospital policy in real life
COHERE_TIMEOUT_SECONDS = 20          # Fall back to the saved result after this

# Not in the AGENTS.md table. A note with no saved result has nothing to fall back to, and
# the Dec 9 tests saw extraction take 12 to 31 s, so it gets a longer limit.
COHERE_UNCACHED_TIMEOUT_SECONDS = 75
REASONS_SHOWN = 3                    # issue M2: the three inputs that moved the score most
ADMISSION_BED = "4"                  # A note names no bed. The admitted patient takes bed 4 of the sample ward

# Not in the AGENTS.md table. What 0 and 1 mean for the model's `sex` input has not been
# confirmed in HDN (issue M2 asks for it with the export). While this is None, predict() uses
# the model's median for sex and lists it in `imputed`. Once confirmed, set it to
# {"female": 0, "male": 1} or the reverse.
SEX_CODES = None
