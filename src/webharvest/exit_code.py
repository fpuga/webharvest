"""Exit codes of ``webharvest``. The output contract (ticket 04) completes the set."""

from enum import IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0
    # The harvest failed for a reason outside webharvest (remote refusal, network).
    BUSINESS_ERROR = 1
    # Invalid usage or configuration, or an internal error. argparse also exits 2.
    ANOMALY = 2
