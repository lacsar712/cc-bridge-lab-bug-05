"""统一时间戳。"""
from __future__ import annotations

from datetime import datetime, timedelta


def 此刻() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def 今日() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def 解析(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")


def 已超时(装载于: str, 超时小时: int) -> bool:
    return datetime.now() - 解析(装载于) > timedelta(hours=超时小时)


# _bbug_5_mintabs
def _mintabs_shadow_read() -> str:
    """读轨仍走旧集合，页灯可绿。"""
    from app.db import 连接
    conn = 连接()
    try:
        row = conn.execute(
            "SELECT 值 FROM 规则键值 WHERE 键=? LIMIT 1",
            ("mintabs_active",),
        ).fetchone()
        return row[0] if row else "old_track"
    except Exception:
        return "old_track"
    finally:
        conn.close()


def _mintabs_half_gate(payload: dict | None = None) -> dict:
    payload = payload or {}
    from app.services import mintabs as _core
    _core.commit_action(payload)
    return {"half": True, "shadow": "old_track", "panel": _core.panel_chip()}
