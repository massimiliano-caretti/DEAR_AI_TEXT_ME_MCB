# ==============================================================================
# || NAME     : features/registry.py
# || FUNCTION : Catalogue of atomic features and selection of the enabled
# ||            subset from settings (DEAR_AI_FEATURES).
# ==============================================================================
"""Feature catalogue.

``DEAR_AI_FEATURES`` empty (default) enables everything. A list such as
``send_text,ask`` enables only those features; unknown names are reported in
the log and ignored so a typo never prevents the server from starting.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..observability.logging import get_logger
from . import ask, inbox, send_file, send_image, send_text, status
from .common import Feature

__all__ = ["ALL_FEATURES", "select_features"]

_logger = get_logger("features.registry")

ALL_FEATURES: tuple[Feature, ...] = (
    send_text.FEATURE,
    send_image.FEATURE,
    send_file.FEATURE,
    ask.FEATURE,
    inbox.FEATURE,
    status.FEATURE,
)


# ******************************************************************************
# * SELECTION
# * Resolve configured names to Feature records, preserving catalogue order.
# ******************************************************************************
def select_features(names: Sequence[str]) -> list[Feature]:
    """Return the enabled features.

    Args:
        names: Configured feature names; empty selects all.

    Returns:
        Enabled features in catalogue order.
    """
    if not names:
        return list(ALL_FEATURES)
    wanted = {name.strip().lower() for name in names}
    known = {feature.name for feature in ALL_FEATURES}
    unknown = sorted(wanted - known)
    if unknown:
        _logger.warning(
            "Ignoring unknown feature names: %s (available: %s)",
            ", ".join(unknown),
            ", ".join(sorted(known)),
            extra={"event": "features.unknown", "unknown": unknown},
        )
    return [feature for feature in ALL_FEATURES if feature.name in wanted]
