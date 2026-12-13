"""Workspace policy. Kept local when the common engine is upgraded."""
import datetime as dt

CHANNELS = {
    "carousel": "threads_carousel",
    "text_chain": "threads_text_chain",
    "voiced_reel": "ig_reel_dm",
    "hl08_wireframe": "ig_reel_dm",
}

TIMEZONE = None
CONVERSION_WEIGHT = "conversion"
SEPARATE_TARGETS = False
SHORT_FRESH_ONLY = False
REQUIRE_RECOVERY_SIGNAL = False
START_REASON = "collect_more_days"
ZERO_SIGNAL_FIELDS = {'likes'}


def matches_profile(cfg, profile):
    return True  # The starter uses the configured allowlist without a fixed brand.
