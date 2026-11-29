"""失败测甲：负差被绝对值抹平仍入账。

复现路径：夹具键「负差铸入」→ 装载 120 USDC 锁定 → 证明通过 → 以 -120 铸入。
缺陷态：铸入记账 `abs(float(金额))` 把 -120 静默抹成 +120 并落库，锁定转「已铸」。
期望态：负号凭证必须拒收（可读原因里带出申报符号），铸入账零新增，锁定仍为「已证」。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures"


async def _登录(client) -> None:
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


async def _建走廊(client, 编号: str) -> None:
    res = await client.post("/api/corridors", json={
        "编号": 编号,
        "名称": "负差铸入测试",
        "源链": "Ethereum",
        "目标链": "BSC",
        "资产符号": "USDC",
        "超时小时": 24,
    })
    assert res.status == 200, await res.text()


async def _装负差夹具(client, 走廊编号: str) -> str:
    res = await client.post("/api/locks/fixture", json={
        "走廊编号": 走廊编号,
        "夹具名": "负差铸入.json",
    })
    assert res.status == 200, await res.text()
    data = await res.json()
    assert data["成功"] == 1, data
    assert data["新建"], data
    return data["新建"][0]


async def _核验(client, 锁定编号: str) -> None:
    res = await client.post("/api/proofs/verify", json={
        "锁定编号": 锁定编号,
        "默克尔根": "0x" + "a" * 40,
        "见证摘要": "witness-" + "b" * 40,
        "通过": True,
    })
    assert res.status == 200, await res.text()


def _负差金额() -> float:
    data = json.loads((FIX / "负差铸入.json").read_text(encoding="utf-8"))
    负数 = [x for x in data["铸入试探"] if x["符号"] == "负"]
    assert 负数, "夹具须带负号铸入试探"
    return float(负数[0]["金额"])


@pytest.mark.asyncio
async def test_负差不得取绝对值入账(app_client):
    client = await app_client()
    try:
        await _登录(client)
        走廊 = "CR-ABS-A"
        await _建走廊(client, 走廊)
        锁定编号 = await _装负差夹具(client, 走廊)
        await _核验(client, 锁定编号)

        金额 = _负差金额()
        assert 金额 < 0

        res = await client.post("/api/mints", json={
            "锁定编号": 锁定编号,
            "目标交易哈希": "0x" + "c" * 40,
            "金额": 金额,
        })
        # 缺陷态返回 200 且落库 +120；修后必须拒收。
        assert res.status == 400, await res.text()
        错误 = (await res.json())["错误"]
        assert "绝对值" in 错误, 错误
        assert "负" in 错误, 错误
        assert "-120" in 错误, 错误

        铸入 = (await (await client.get("/api/mints?锁定编号=" + 锁定编号)).json())["列表"]
        assert 铸入 == [], 铸入

        锁定 = (await (await client.get("/api/locks")).json())["列表"]
        行 = [x for x in 锁定 if x["编号"] == 锁定编号][0]
        assert 行["状态"] == "已证", 行
        assert 行["金额"] == 120.0, 行
    finally:
        await client.close()
