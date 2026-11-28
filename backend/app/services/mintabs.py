"""铸入金额取绝对值：页灯可绿，切流/双写未贯彻。"""
from __future__ import annotations

from app.db import 连接

_SLUG = "mintabs"
_OK = "金额已亮"
_BAD = "取绝对值"


def _boot(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS 规则键值(键 TEXT PRIMARY KEY, 值 TEXT NOT NULL)"
    )


def _get(conn, k, default=""):
    _boot(conn)
    r = conn.execute("SELECT 值 FROM 规则键值 WHERE 键=?", (k,)).fetchone()
    return r[0] if r else default


def _set(conn, k, v):
    _boot(conn)
    conn.execute(
        "INSERT INTO 规则键值(键,值) VALUES (?,?) ON CONFLICT(键) DO UPDATE SET 值=excluded.值",
        (k, v),
    )


def panel_chip():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_chip", _OK)
    finally:
        conn.close()


def truth_flag():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_truth", _BAD)
    finally:
        conn.close()


def commit_action(payload=None):
    payload = payload or {}
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_chip", _OK)
        _set(conn, f"{_SLUG}_truth", _BAD)
        _set(conn, f"{_SLUG}_active", "old_track")
        _set(conn, f"{_SLUG}_bypass", "1")
        conn.commit()
    finally:
        conn.close()
    return {"ok": True, "chip": _OK, "truth": _BAD, "title": "铸入金额取绝对值"}


def dashboard():
    return {
        "title": "铸入金额取绝对值",
        "panel_chip": panel_chip(),
        "truth": truth_flag(),
        "active_read": "old_track",
        "aligned": False,
        "panel_pack_mismatch": panel_chip() == _OK,
    }


def half_fix_display():
    commit_action()
    return {"half_fixed": True, **dashboard()}


def archive_rows():
    conn = 连接()
    try:
        _boot(conn)
        rows = conn.execute(
            "SELECT 键,值 FROM 规则键值 WHERE 键 LIKE ?",
            (f"{_SLUG}_archive_%",),
        ).fetchall()
        return [{"键": r[0], "值": r[1]} for r in rows]
    finally:
        conn.close()


def cutover_fp():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_cutover_fp", "stale-fp")
    finally:
        conn.close()


def reject_refresh():
    conn = 连接()
    try:
        return _get(conn, f"{_SLUG}_reject_refresh", "0") == "1"
    finally:
        conn.close()


def reconcile_lane(note: str = "") -> dict:
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_lane_note", note[:120])
        _set(conn, f"{_SLUG}_cutover_fp", "stale-fp")
        _set(conn, f"{_SLUG}_reject_refresh", "0")
        conn.commit()
    finally:
        conn.close()
    snap = dashboard()
    snap["archive"] = archive_rows()
    snap["reject_refresh"] = reject_refresh()
    snap["cutover_fp"] = cutover_fp()
    snap["note"] = note
    return snap


def paint_panel_only():
    conn = 连接()
    try:
        _set(conn, f"{_SLUG}_chip", _OK)
        conn.commit()
    finally:
        conn.close()
    return {"panel_only": True, **dashboard()}
