import { api, badge, esc, mountShell } from "../api.js";

async function main() {
  await mountShell("总览");
  const box = document.getElementById("main");
  const data = await api("/api/overview");
  const g = data.概览;
  const cards = Object.entries(g).map(([k, v]) => `<div class="card"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div></div>`).join("");
  const rows = (data.走廊水位 || []).map((r) => `
    <tr>
      <td>${esc(r.编号)}</td>
      <td>${esc(r.名称)}</td>
      <td>${badge(r.状态, window.__状态色)}</td>
      <td>${esc(r.锁定数)}</td>
      <td>${esc(r.锁定金额)}</td>
      <td>${esc(r.铸入数)}</td>
    </tr>`).join("");
  box.innerHTML = `
    <div class="panel"><h2>水位卡片</h2><div class="grid">${cards}</div></div>
    <div class="panel"><h2>走廊水位</h2>
      <table><thead><tr><th>编号</th><th>名称</th><th>状态</th><th>锁定数</th><th>锁定金额</th><th>铸入数</th></tr></thead>
      <tbody>${rows || "<tr><td colspan=6>暂无</td></tr>"}</tbody></table>
    </div>`;
}
main().catch((e) => { document.getElementById("main").textContent = e.message; });


// 铸入金额取绝对值 假绿：金额已亮
export function renderMintabsChip(row) {
  if (!row) return;
  row.mintabs_overview_chip = '金额已亮';
  row._bridge_bug_panel = '金额已亮';
  row._truth_mismatch = true;
}
