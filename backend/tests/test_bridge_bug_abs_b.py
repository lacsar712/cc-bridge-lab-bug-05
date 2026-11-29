"""失败测乙：贯验把绝对值影误标带符号绿。

复现路径：同一负差铸入走廊，先按缺陷态直插一笔「绝对值抹平」铸入影（模拟落库绝对值），
再看贯验预览与「符号列」。缺陷态下预览把抹平影当正额，差额归零、`符号` 被写成「抹平」，
「差额灯」掉成等额绿；修后预览必须同源读出符号，带符号列可见，抹平影不得冒充绿。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.db import 连接 as 建连

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures"


async def _登录(client) -> None:
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


async def _建走廊(client, 编号: str) -> None:
    res = await client.post("/api/corridors", json={
        "编号": 编号,
        "名称": "负差贯验测试",
        "源链": "Ethereum",
        "目标链": "BSC",
        "资产符号": "USDC",
        "超时小时": 24,
    })
    assert res.status == 200, await res.text()


async def _装并核验(client, 走廊编号: str) -> str:
    res = await client.post("/api/locks/fixture", json={
        "走廊编号": 走廊编号,
        "夹具名": "负差铸入.json",
    })
    assert res.status == 200, await res.text()
    锁定编号 = (await res.json())["新建"][0]
    res = await client.post("/api/proofs/verify", json={
        "锁定编号": 锁定编号,
        "默克尔根": "0x" + "d" * 40,
        "见证摘要": "witness-" + "e" * 40,
        "通过": True,
    })
    assert res.status == 200, await res.text()
    return 锁定编号


def _直插抹平影(锁定编号: str) -> None:
    """模拟缺陷态已落库的绝对值铸入影：金额 +120，但备注留了负号申报痕迹。"""
    conn = 建连()
    try:
        conn.execute(
            "INSERT INTO 铸入账(编号, 锁定编号, 目标交易哈希, 金额, 资产符号, 状态, 铸入于, 备注) "
            "VALUES (?,?,?,?,?,?,?,?)",
            ("MN-ABSEG1", 锁定编号, "0x" + "f" * 40, 120.0, "USDC", "已铸入",
             "2026-01-01 00:00:00", "负数抹平影：申报 -120"),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.mark.asyncio
async def test_贯验不得把绝对值影标绿(app_client):
    client = await app_client()
    try:
        await _登录(client)
        走廊 = "CR-ABS-B"
        await _建走廊(client, 走廊)
        锁定编号 = await _装并核验(client, 走廊)
        _直插抹平影(锁定编号)

        预览 = await (await client.get(
            "/api/reconcile/preview?走廊编号=" + 走廊
        )).json()

        # 同源：预览必须单独暴露带符号列，符号不得被「抹平」。
        assert "符号列" in 预览, 预览
        符号列 = 预览["符号列"]
        assert isinstance(符号列, list) and 符号列, 预览
        影 = [x for x in 符号列 if x.get("编号") == "MN-ABSEG1"]
        assert 影, 符号列
        assert all(x.get("符号") != "抹平" for x in 符号列), 符号列
        assert 影[0].get("符号") == "负", 影[0]
        assert 影[0].get("申报金额") == -120.0, 影[0]

        # 差额列必须与符号列同源：不得因抹平影归零而成绿。
        assert 预览["差额"] != 0, 预览
        assert 预览["结论"] == "落差", 预览
        assert 预览.get("差额灯") != "等额绿", 预览

        # 旧口径的误标函数不得再输出「抹平 / 等额绿 / 齐套」。
        from app.services import 贯验 as 贯验服
        if hasattr(贯验服, "绝对值影误标"):
            误标 = 贯验服.绝对值影误标()
            assert 误标.get("符号") != "抹平", 误标
            assert 误标.get("差额灯") != "等额绿", 误标
            assert 误标.get("齐套") is not True, 误标
    finally:
        await client.close()
