"""铸入金额取绝对值审计汇总。"""
from __future__ import annotations

from app.services import mintabs as core
from app.services import mintabs_cutover as cut
from app.services import mintabs_dualwrite as dual


def audit_summary():
    return {
        "core": core.dashboard(),
        "cutover": cut.board(),
        "dual": dual.dual_board(),
        "half": core.half_fix_display(),
    }
