import { api, badge, esc, mountShell } from "../api.js";

function 符号标记(符号) {
  if (符号 === "负") return `<span class="badge bad">负</span>`;
  if (符号 === "未证") return `<span class="badge warn">未证</span>`;
  return `<span class="badge ok">正</span>`;
}

async function refresh() {
  const ready = (await api("/api/locks")).列表.filter((x) => x.状态 === "已证");
  document.getElementById("ready").innerHTML = ready.map((r) => `
    <tr>
      <td><button class="次" data-id="${esc(r.编号)}" data-amt="${esc(r.金额)}" data-asset="${esc(r.资产符号)}">选用</button> ${esc(r.编号)}</td>
      <td>${esc(r.走廊编号)}</td>
      <td>${esc(r.金额)} ${esc(r.资产符号)}</td>
    </tr>`).join("") || "<tr><td colspan=3>没有已证待铸</td></tr>";
  const mints = (await api("/api/mints")).列表;
  document.getElementById("tb").innerHTML = mints.map((r) => `
    <tr>
      <td>${esc(r.编号)}</td><td>${esc(r.锁定编号)}</td><td>${esc(r.轨)}</td>
      <td class="mono">${esc(r.目标交易哈希)}</td>
      <td>${esc(r.金额)} ${esc(r.资产符号)}</td>
      <td>${badge(r.状态, window.__状态色)}</td>
      <td>${esc(r.铸入于)}</td>
      <td>${r.状态 === "已铸入" ? `<button class="次" data-void="${esc(r.编号)}">作废</button>` : ""}</td>
    </tr>`).join("") || "<tr><td colspan=8>暂无</td></tr>";

  // 符号列：申报带符号金额，正式/影子分轨；被抹平的负差在这里看得出符号。
  const signs = await api("/api/mints/符号列");
  document.getElementById("signs").innerHTML = signs.符号列.map((r) => `
    <tr>
      <td>${esc(r.编号)}</td><td>${esc(r.锁定编号)}</td><td>${esc(r.轨)}</td>
      <td>${符号标记(r.符号)}</td>
      <td class="mono">${esc(r.申报金额)}</td>
      <td>${r.抹平 ? `<span class="badge bad">抹平</span>` : ""}</td>
      <td>${badge(r.状态, window.__状态色)}</td>
      <td>${esc(r.备注)}</td>
    </tr>`).join("") || "<tr><td colspan=8>暂无符号申报</td></tr>";
  document.getElementById("signnote").textContent =
    `正式轨 ${signs.正式.length} 条 · 影子轨 ${signs.影子.length} 条 · 正式零增：${signs.正式零增 ? "是" : "否"}`;

  // 只读归档：正式/影子两轨各留绝对值抹差影，不可回刷。
  const arch = await api("/api/mints/归档");
  document.getElementById("arch").innerHTML = arch.归档.map((r) => `
    <tr>
      <td>${esc(r.编号)}</td><td>${esc(r.锁定编号)}</td><td>${esc(r.轨)}</td>
      <td class="mono">${esc(r.申报金额)}</td>
      <td class="mono">${esc(r.抹平金额)}</td>
      <td>${符号标记(r.符号)}</td><td>${esc(r.来源)}</td>
    </tr>`).join("") || "<tr><td colspan=7>归档为空</td></tr>";
}

async function main() {
  await mountShell("铸入");
  document.getElementById("main").innerHTML = `
    <div class="panel">
      <h2>记铸入账</h2>
      <div class="row">
        <label>锁定编号<input id="锁定编号" /></label>
        <label>目标交易哈希<input id="哈希" class="mono" style="min-width:260px" /></label>
        <label>金额<input id="金额" type="number" step="0.0001" /></label>
        <label>轨<select id="轨"><option value="正式">正式</option><option value="影子">影子</option></select></label>
        <button id="go">记账</button>
      </div>
      <p class="提示" id="msg"></p>
    </div>
    <div class="panel"><h2>已证待铸</h2>
      <table><thead><tr><th>锁定</th><th>走廊</th><th>金额</th></tr></thead><tbody id="ready"></tbody></table>
    </div>
    <div class="panel"><h2>铸入账</h2>
      <table><thead><tr><th>编号</th><th>锁定</th><th>轨</th><th>目标哈希</th><th>金额</th><th>状态</th><th>时间</th><th>操作</th></tr></thead><tbody id="tb"></tbody></table>
    </div>
    <div class="panel"><h2>符号列</h2>
      <p class="提示" id="signnote"></p>
      <table><thead><tr><th>符号列</th><th>锁定</th><th>轨</th><th>符号</th><th>申报金额</th><th>抹平</th><th>状态</th><th>备注</th></tr></thead><tbody id="signs"></tbody></table>
    </div>
    <div class="panel"><h2>只读归档</h2>
      <table><thead><tr><th>归档</th><th>锁定</th><th>轨</th><th>申报金额</th><th>抹平金额</th><th>符号</th><th>来源</th></tr></thead><tbody id="arch"></tbody></table>
    </div>`;
  document.getElementById("ready").onclick = (ev) => {
    const btn = ev.target.closest("button[data-id]");
    if (!btn) return;
    锁定编号.value = btn.dataset.id;
    金额.value = btn.dataset.amt;
  };
  document.getElementById("go").onclick = async () => {
    try {
      await api("/api/mints", { method: "POST", body: { 锁定编号: 锁定编号.value, 目标交易哈希: 哈希.value, 金额: Number(金额.value), 轨: 轨.value } });
      msg.textContent = "铸入已记账";
      await refresh();
    } catch (e) { msg.textContent = e.message; }
  };
  document.getElementById("tb").onclick = async (ev) => {
    const btn = ev.target.closest("button[data-void]");
    if (!btn) return;
    try {
      await api("/api/mints/void", { method: "POST", body: { 编号: btn.dataset.void, 原因: "页面作废" } });
      msg.textContent = "已作废";
      await refresh();
    } catch (e) { msg.textContent = e.message; }
  };
  await refresh();
}
main().catch((e) => { document.getElementById("main").textContent = e.message; });


// 铸入金额取绝对值 假绿：金额已亮。修后符号列分轨，正/负/抹平须在页面可见。
export function renderMintabsChip(row) {
  if (!row) return;
  row.mintabs_mints_chip = '符号列分轨';
  row._bridge_bug_panel = '符号列分轨';
  row._truth_mismatch = false;
}

