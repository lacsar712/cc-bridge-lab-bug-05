"""目标链铸入记账。

符号纪律：申报金额带符号落库，负差凭证拒收且不留正式账；符号列单独留痕，
正式/影子分册，归档只读不可回刷。
"""
from __future__ import annotations

import uuid

from app.db import 连接
from app.services import 走廊 as 走廊服
from app.services import 桥规 as 规
from app.services import 锁定 as 锁定服
from app.services import 校验 as 校
from app.services.时间 import 此刻

轨们 = ("正式", "影子")


def _规轨(payload: dict) -> str:
    轨 = str(payload.get("轨") or "正式").strip()
    if 轨 not in 轨们:
        raise ValueError(f"轨只能是 正式 或 影子，收到 {轨}")
    return 轨


def _符号(金额: float) -> str:
    if 金额 < 0:
        return "负"
    if 金额 == 0:
        return "零"
    return "正"


def _留符号(conn, 锁定编号: str, 轨: str, 申报金额: float,
           状态: str, 备注: str = "", 抹平: float = 0.0) -> str:
    """登记一行符号列；返回符号列编号。抹平金额非零时视为绝对值影。"""
    编号 = "SY-" + uuid.uuid4().hex[:8].upper()
    conn.execute(
        "INSERT INTO 铸入符号列(编号, 锁定编号, 轨, 申报金额, 符号, 抹平, 状态, 备注, 记于) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (编号, 锁定编号, 轨, float(申报金额), _符号(float(申报金额)),
         1 if abs(抹平) > 0 else 0, 状态, 备注, 此刻()),
    )
    return 编号


def _归档(conn, 锁定编号: str, 轨: str, 申报金额: float, 来源: str) -> None:
    """只读归档双写：正式/影子两轨各落一条，记带符号申报与绝对值抹平量。"""
    conn.execute(
        "INSERT INTO 铸入归档(编号, 锁定编号, 轨, 申报金额, 抹平金额, 符号, 来源, 归档于) "
        "VALUES (?,?,?,?,?,?,?,?)",
        ("AR-" + uuid.uuid4().hex[:8].upper(), 锁定编号, 轨, float(申报金额),
         abs(float(申报金额)), _符号(float(申报金额)), 来源, 此刻()),
    )


def 列表(锁定编号: str | None = None) -> list[dict]:
    conn = 连接()
    try:
        if 锁定编号:
            rows = conn.execute(
                "SELECT * FROM 铸入账 WHERE 锁定编号=? ORDER BY 铸入于 DESC", (锁定编号,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 铸入账 ORDER BY 铸入于 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 取(编号: str) -> dict:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 铸入账 WHERE 编号=?", (编号,)).fetchone()
        if not row:
            raise ValueError(f"铸入账不存在：{编号}")
        return dict(row)
    finally:
        conn.close()


def 符号列() -> dict:
    """符号列：申报带符号金额一览，正式/影子分轨；正式零增可单独看。"""
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 铸入符号列 ORDER BY 记于 DESC, 编号 DESC"
        ).fetchall()
        正式 = [dict(r) for r in rows if r["轨"] == "正式"]
        影子 = [dict(r) for r in rows if r["轨"] == "影子"]
        # 正式零增：凡在正式轨被拒收负号申报的锁定，正式账都不得有已铸入落账。
        拒收锁定 = {
            r["锁定编号"] for r in 正式 if r["状态"] == "拒收" and float(r["申报金额"]) < 0
        }
        漏账 = conn.execute(
            "SELECT COUNT(*) FROM 铸入账 WHERE 轨='正式' AND 状态='已铸入' AND 锁定编号 IN (%s)"
            % ",".join("?" * len(拒收锁定)),
            tuple(拒收锁定),
        ).fetchone()[0] if 拒收锁定 else 0
        return {
            "符号列": [dict(r) for r in rows],
            "正式": 正式,
            "影子": 影子,
            "正式零增": int(漏账) == 0,
            "分轨": True,
        }
    finally:
        conn.close()


def 归档() -> dict:
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 铸入归档 ORDER BY 归档于 DESC, 编号 DESC"
        ).fetchall()
        return {"归档": [dict(r) for r in rows], "只读": True}
    finally:
        conn.close()


def 记账(payload: dict) -> dict:
    锁定编号 = str(payload.get("锁定编号", "")).strip()
    lock = 锁定服.取(锁定编号)
    if 规.是否开启("铸入须先证明", True):
        校.断言锁定可铸(lock["状态"])
    elif lock["状态"] not in ("已证", "待证"):
        raise ValueError(f"状态 {lock['状态']} 不可铸入")
    轨 = _规轨(payload)
    目标哈希 = 校.检查哈希(str(payload.get("目标交易哈希", "")), "目标交易哈希")
    原始 = payload.get("金额", lock["金额"])
    try:
        申报 = float(原始)
    except (TypeError, ValueError) as exc:
        raise ValueError("金额必须是数字") from exc
    if 申报 < 0:
        # 负差凭证拒收：不得取绝对值。仅留符号列痕迹（抹平=1），正式账零增。
        # 只读归档双写：正式/影子两轨各落绝对值抹差影，可见符号已被抹平。
        conn = 连接()
        try:
            _留符号(conn, 锁定编号, 轨, 申报, "拒收",
                    备注=f"负号申报被拒收，禁止取绝对值 {申报:g}", 抹平=abs(申报))
            _归档(conn, 锁定编号, 轨, 申报, "绝对值抹差影")
            conn.commit()
        finally:
            conn.close()
        raise ValueError(f"金额为负（{申报:g}），禁止取绝对值入账；负差凭证须原样呈现符号，不可抹平")
    if 申报 == 0:
        raise ValueError("金额必须大于 0")
    金额 = 申报
    资产 = str(payload.get("资产符号") or lock["资产符号"]).strip()
    if 资产 != lock["资产符号"]:
        raise ValueError("铸入资产必须与锁定一致")
    if 规.是否开启("禁止混走廊铸入", True):
        走廊服.取(lock["走廊编号"])
    备注 = str(payload.get("备注", "")).strip()
    编号 = "MN-" + uuid.uuid4().hex[:8].upper()
    conn = 连接()
    try:
        if conn.execute(
            "SELECT 1 FROM 铸入账 WHERE 锁定编号=? AND 状态='已铸入' AND 轨=?",
            (锁定编号, 轨),
        ).fetchone():
            raise ValueError("该锁定已铸入，勿重复记账")
        if conn.execute("SELECT 1 FROM 铸入账 WHERE 目标交易哈希=?", (目标哈希,)).fetchone():
            raise ValueError("目标交易哈希已存在")
        if conn.execute("SELECT 1 FROM 回退匣 WHERE 锁定编号=?", (锁定编号,)).fetchone():
            raise ValueError("已入回退匣的锁定不可铸入")
        conn.execute(
            "INSERT INTO 铸入账(编号, 锁定编号, 目标交易哈希, 金额, 资产符号, 状态, 铸入于, 备注, 轨) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (编号, 锁定编号, 目标哈希, 金额, 资产, "已铸入", 此刻(), 备注, 轨),
        )
        _留符号(conn, 锁定编号, 轨, 申报, "入账", 备注=备注)
        _归档(conn, 锁定编号, 轨, 申报, "入账凭证")
        conn.execute("UPDATE 锁定收据 SET 状态='已铸' WHERE 编号=?", (锁定编号,))
        conn.commit()
    finally:
        conn.close()
    return 取(编号)


def 作废(编号: str, 原因: str) -> dict:
    row = 取(编号)
    if row["状态"] != "已铸入":
        raise ValueError("只有已铸入记录可作废")
    conn = 连接()
    try:
        conn.execute(
            "UPDATE 铸入账 SET 状态='作废', 备注=? WHERE 编号=?",
            ((原因 or "作废").strip(), 编号),
        )
        # 回滚锁定到已证，允许重新铸或回退
        conn.execute("UPDATE 锁定收据 SET 状态='已证' WHERE 编号=?", (row["锁定编号"],))
        conn.commit()
    finally:
        conn.close()
    return 取(编号)
