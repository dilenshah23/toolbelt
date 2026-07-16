"""Exit codes shared by every toolbelt command.

Attributes:
    OK: Command completed and found nothing wrong (0).
    ISSUES: Command found problems (gaps, collisions, conflicts) or an
        operation was aborted before making changes (1).
    USAGE: Invalid invocation; emitted by the CLI framework itself (2).
"""

from __future__ import annotations

OK = 0
ISSUES = 1
USAGE = 2
