"""The switches lintel's own tests read from the environment: the only module that reads them, and their defaults.

LINTEL_TESTS_REQUIRE_TOOLS=1 (CI) makes a skipped test a failure, so a missing tool cannot read as a pass.
LINTEL_TESTS_BASH names the bash the gate's scripts run under; /bin/bash on a Mac is the 3.2 every Mac has."""

import os

_values = {"LINTEL_TESTS_REQUIRE_TOOLS": "0", "LINTEL_TESTS_BASH": "/bin/bash", **os.environ}
if _values["LINTEL_TESTS_REQUIRE_TOOLS"] not in ("0", "1"):
    raise ValueError(f"LINTEL_TESTS_REQUIRE_TOOLS must be 0 or 1, not {_values['LINTEL_TESTS_REQUIRE_TOOLS']!r}")

REQUIRE_TOOLS = _values["LINTEL_TESTS_REQUIRE_TOOLS"] == "1"
BASH = _values["LINTEL_TESTS_BASH"]
