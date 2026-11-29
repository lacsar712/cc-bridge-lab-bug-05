"""争用失败测：双写金额互盖绝对值法。

复现路径：正式轨与影子轨各建一条负差锁定（夹具键「负差铸入」起手），并发双请求记账。
缺陷态两轨都以 `abs` 落库，正式列与影子列金额互相抹平；修后两轨各留带符号申报，
禁止互借字段：正式列零增仍可单独看，影子/归档不得覆盖正式。
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "fixtures"


async def _登录(client) -> None:
    res = await client.post("/api/login", json={"账号": "admin", "密码": "123456"})
    assert res.status == 200


async def _建走廊(client, 编号: str, 名称: str) -> None:
    res = await client.post("/api/corridors", json={
        "编号": 编号,
        "名称": 名称,
        "源链": "Ethereum",
        "目标链": "BSC",
        "资产符号": "USDC",
        "超时小时": 24,
    })
    assert res.status == 200, await res.text()


async def _核验(client, 锁定编号: str, 根字符: str) -> None:
    res = await client.post("/api/proofs/verify", json={
        "锁定编号": 锁定编号,
        "默克尔根": "0x" + 根字符 * 40,
        "见证摘要": "witness-" + 根字符 * 40,
        "通过": True,
    })
    assert res.status == 200, await res.text()


async def _正式轨锁定(client, 走廊编号: str) -> str:
    """正式轨从夹具键「负差铸入」起手。"""
    res = await client.post("/api/locks/fixture", json={
        "走廊编号": 走廊编号,
        "夹具名": "负差铸入.json",
    })
    assert res.status == 200, await res.text()
    新建 = (await res.json())["新建"]
    assert 新建, "夹具应装载一条正式锁定"
    锁定编号 = 新建[0]
    await _核验(client, 锁定编号, "1")
    return 锁定编号


async def _影子轨锁定(client, 走廊编号: str) -> str:
    """影子轨用不同源哈希单独落一条，避免同哈希幂等吞掉。"""
    res = await client.post("/api/locks/manual", json={
        "走廊编号": 走廊编号,
        "源交易哈希": "0x" + "9" * 40,
        "金额": 118.5,
        "锁定高度": 210202,
        "备注": "影子轨锁定",
    })
    assert res.status == 200, await res.text()
    锁定编号 = (await res.json())["编号"]
    await _核验(client, 锁定编号, "2")
    return 锁定编号


@pytest.mark.asyncio
async def test_双写不得互盖绝对值(app_client):
    client = await app_client()
    try:
        await _登录(client)
        正式走廊, 影子走廊 = "CR-ABS-C1", "CR-ABS-C2"
        await _建走廊(client, 正式走廊, "负差双写正式")
        await _建走廊(client, 影子走廊, "负差双写影子")

        正式锁定 = await _正式轨锁定(client, 正式走廊)
        影子锁定 = await _影子轨锁定(client, 影子走廊)

        正式金额, 影子金额 = -120.0, -118.5   # 两轨带符号金额不同，互盖即露馅

        async def _记(锁定编号: str, 金额: float, 哈希: str, 轨: str):
            return await client.post("/api/mints", json={
                "锁定编号": 锁定编号,
                "目标交易哈希": "0x" + 哈希 * 40,
                "金额": 金额,
                "轨": 轨,
            })

        # 并发双请求：正式列与影子列同时记账，禁止互盖。
        甲, 乙 = await asyncio.gather(
            _记(正式锁定, 正式金额, "3", "正式"),
            _记(影子锁定, 影子金额, "4", "影子"),
        )
        assert 甲.status == 400, await 甲.text()
        assert "绝对值" in (await 甲.json())["错误"]
        assert 乙.status == 400, await 乙.text()
        assert "绝对值" in (await 乙.json())["错误"]

        for 锁定编号 in (正式锁定, 影子锁定):
            列 = (await (await client.get("/api/mints?锁定编号=" + 锁定编号)).json())["列表"]
            assert 列 == [], 列

        # 符号列：两轨各留带符号申报，正式列零增可单独看，影子不得借正式字段。
        符号列 = await (await client.get("/api/mints/符号列")).json()
        rows = 符号列["符号列"]
        正式行 = [x for x in rows if x["锁定编号"] == 正式锁定 and x["轨"] == "正式"]
        影子行 = [x for x in rows if x["锁定编号"] == 影子锁定 and x["轨"] == "影子"]
        assert 正式行 and 正式行[0]["符号"] == "负", rows
        assert 影子行 and 影子行[0]["符号"] == "负", rows
        assert 正式行[0]["申报金额"] == 正式金额, 正式行
        assert 影子行[0]["申报金额"] == 影子金额, 影子行
        assert 正式行[0]["申报金额"] != 影子行[0]["申报金额"], (正式行, 影子行)
        assert 符号列["正式零增"] is True, 符号列

        # 归档只读：影子与正式两轨都有归档影，且不可回写覆盖正式。
        归档 = await (await client.get("/api/mints/归档")).json()
        归档轨 = {(x["锁定编号"], x["轨"]) for x in 归档["归档"]}
        assert (正式锁定, "正式") in 归档轨, 归档
        assert (影子锁定, "影子") in 归档轨, 归档
        assert 归档["只读"] is True, 归档
        写回 = await client.post("/api/mints/归档", json={"锁定编号": 正式锁定, "金额": 999})
        assert 写回.status in (404, 405), await 写回.text()
    finally:
        await client.close()
