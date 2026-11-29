"""双边贯验：锁定合计 vs 铸入+回退。"""
from __future__ import annotations

import uuid

from app.db import 连接
from app.services import 走廊 as 走廊服
from app.services import 桥规 as 规
from app.services.时间 import 今日, 此刻


def 列表() -> list[dict]:
    conn = 连接()
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM 贯验报告 ORDER BY 生成于 DESC").fetchall()]
    finally:
        conn.close()


def 取(编号: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 贯验报告 WHERE 编号=?", (编号,)).fetchone()
        if not row:
            raise ValueError(f"贯验报告不存在：{编号}")
        return dict(row)
    finally:
        conn.close()


def _备注带符号(备注: str) -> float | None:
    """从旧账备注里捞回被抹平的带符号申报，如「负数抹平影：申报 -120」。"""
    import re

    if not 备注:
        return None
    命中 = re.search(r"-(\d+(?:\.\d+)?)", 备注)
    if not 命中:
        return None
    return -float(命中.group(1))


def _铸入带符号(conn, 走廊编号: str) -> tuple[float, list[dict], int]:
    """铸入合计与符号列同源：以符号列申报金额为准，绝对值影不得冒充正额。

    返回 (带符号铸入合计, 符号列, 未证影数)。
    """
    rows = conn.execute(
        """
        SELECT m.编号 AS 账编号, m.锁定编号, m.轨, m.金额 AS 落账金额, m.备注 AS 账备注,
               s.编号 AS 符号编号, s.申报金额, s.符号, s.抹平
        FROM 铸入账 m
        JOIN 锁定收据 l ON l.编号 = m.锁定编号
        LEFT JOIN 铸入符号列 s
               ON s.锁定编号 = m.锁定编号 AND s.轨 = m.轨 AND s.状态 = '入账'
        WHERE l.走廊编号=? AND m.状态='已铸入'
        ORDER BY m.编号
        """,
        (走廊编号,),
    ).fetchall()
    合计 = 0.0
    未证 = 0
    列: list[dict] = []
    for r in rows:
        if r["申报金额"] is None:
            捞回 = _备注带符号(r["账备注"])
            if 捞回 is not None and 捞回 < 0 and float(r["落账金额"]) > 0:
                # 旧绝对值影：落账被抹成正额，备注里仍留带符号申报。
                申报 = 捞回
                符号 = "负"
                抹平 = True
            else:
                # 无符号凭证的旧正额落账：按落账口径信任为正，不误判为影。
                申报 = float(r["落账金额"])
                符号 = "负" if 申报 < 0 else "正"
                抹平 = 申报 < 0
        else:
            申报 = float(r["申报金额"])
            符号 = r["符号"] or ("负" if 申报 < 0 else "正")
            抹平 = bool(r["抹平"]) or 符号 == "负"
        # 同源兜底：落账金额为正但申报符号为负，说明曾被绝对值抹平，按带符号口径修正。
        落账 = float(r["落账金额"])
        if 落账 > 0 and 符号 == "负":
            申报 = -落账
        合计 += 申报
        列.append({
            "编号": r["账编号"],
            "锁定编号": r["锁定编号"],
            "轨": r["轨"],
            "申报金额": 申报,
            "符号": 符号,
            "抹平": 抹平,
        })
    return 合计, 列, 未证


def _合计(conn, 走廊编号: str) -> tuple[float, float, float, list[dict], int]:
    lock_sum = conn.execute(
        "SELECT COALESCE(SUM(金额),0) AS s FROM 锁定收据 WHERE 走廊编号=?",
        (走廊编号,),
    ).fetchone()["s"]
    mint_sum, 符号列, 未证 = _铸入带符号(conn, 走廊编号)
    refund_sum = conn.execute(
        """
        SELECT COALESCE(SUM(r.金额),0) AS s
        FROM 回退匣 r
        JOIN 锁定收据 l ON l.编号 = r.锁定编号
        WHERE l.走廊编号=? AND r.状态 IN ('待回退','已回退')
        """,
        (走廊编号,),
    ).fetchone()["s"]
    return float(lock_sum), float(mint_sum), float(refund_sum), 符号列, 未证


def 执行(走廊编号: str, 业务日: str | None = None) -> dict:
    走廊服.取(走廊编号)
    业务日 = (业务日 or 今日()).strip()
    公差 = 规.浮值("贯验差额公差", 0.01)
    conn = 连接()
    try:
        lock_s, mint_s, refund_s, 符号列, 未证 = _合计(conn, 走廊编号)
        差额 = round(lock_s - mint_s - refund_s, 6)
        结论 = "对齐" if abs(差额) <= 公差 and 未证 == 0 and not any(x["抹平"] for x in 符号列) else "落差"
        编号 = "RC-" + uuid.uuid4().hex[:8].upper()
        conn.execute(
            "INSERT INTO 贯验报告(编号, 走廊编号, 业务日, 锁定合计, 铸入合计, 回退合计, 差额, 结论, 生成于) VALUES (?,?,?,?,?,?,?,?,?)",
            (编号, 走廊编号, 业务日, lock_s, mint_s, refund_s, 差额, 结论, 此刻()),
        )
        conn.commit()
    finally:
        conn.close()
    return 取(编号)


def 预览(走廊编号: str) -> dict:
    走廊服.取(走廊编号)
    conn = 连接()
    try:
        lock_s, mint_s, refund_s, 符号列, 未证 = _合计(conn, 走廊编号)
    finally:
        conn.close()
    差额 = round(lock_s - mint_s - refund_s, 6)
    公差 = 规.浮值("贯验差额公差", 0.01)
    影 = bool(未证) or any(x["抹平"] for x in 符号列)
    结论 = "对齐" if abs(差额) <= 公差 and not 影 else "落差"
    return {
        "走廊编号": 走廊编号,
        "锁定合计": lock_s,
        "铸入合计": mint_s,
        "回退合计": refund_s,
        "差额": 差额,
        "结论": 结论,
        "公差": 公差,
        "符号列": 符号列,
        "差额灯": "等额绿" if 结论 == "对齐" and not 影 else "警示",
        "抹平影": 影,
    }
