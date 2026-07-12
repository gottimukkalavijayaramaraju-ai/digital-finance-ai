const API = "/api";

async function fetchJSON(url, options) {
  const res = await fetch(url, options);
  return res.json();
}

// ---------- Chat ----------
function appendChatMessage(role, content) {
  const window_ = document.getElementById("chat-window");
  const div = document.createElement("div");
  div.className = `chat-msg ${role}`;
  div.textContent = content;
  window_.appendChild(div);
  window_.scrollTop = window_.scrollHeight;
}

document.getElementById("chat-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("chat-input");
  const message = input.value.trim();
  if (!message) return;

  appendChatMessage("user", message);
  input.value = "";

  const result = await fetchJSON(`${API}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message })
  });

  appendChatMessage("assistant", result.reply || result.error || "Something went wrong.");
  refreshDashboard();
});

// ---------- Dashboard ----------
async function loadSummary() {
  const data = await fetchJSON(`${API}/summary`);
  document.getElementById("summary-balance").textContent = data.balance.toFixed(2);
  document.getElementById("summary-income").textContent = data.income.toFixed(2);
  document.getElementById("summary-expenses").textContent = data.expenses.toFixed(2);

  const breakdown = document.getElementById("category-breakdown");
  breakdown.innerHTML = "";
  const max = Math.max(...data.by_category.map(c => c.total), 1);
  if (data.by_category.length === 0) {
    breakdown.innerHTML = '<p class="muted">No expenses recorded yet this month.</p>';
  }
  data.by_category.forEach(c => {
    const row = document.createElement("div");
    row.className = "category-row";
    row.innerHTML = `
      <div class="category-row-top">
        <span>${c.category}</span>
        <span>${c.total.toFixed(2)}</span>
      </div>
      <div class="bar-bg"><div class="bar-fill" style="width:${(c.total / max) * 100}%"></div></div>
    `;
    breakdown.appendChild(row);
  });
}

async function loadTransactions() {
  const txns = await fetchJSON(`${API}/transactions`);
  const body = document.getElementById("txn-table-body");
  body.innerHTML = "";
  txns.forEach(t => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${t.txn_date}</td>
      <td>${t.description}</td>
      <td>${t.category}</td>
      <td class="${t.amount >= 0 ? 'amount-positive' : 'amount-negative'}">${t.amount.toFixed(2)}</td>
      <td><button class="delete-btn" data-id="${t.id}">Delete</button></td>
    `;
    body.appendChild(tr);
  });
  body.querySelectorAll(".delete-btn").forEach(btn => {
    btn.addEventListener("click", async () => {
      await fetch(`${API}/transactions/${btn.dataset.id}`, { method: "DELETE" });
      refreshDashboard();
    });
  });
}

async function loadChatHistory() {
  const history = await fetchJSON(`${API}/chat/history`);
  const window_ = document.getElementById("chat-window");
  history.forEach(h => appendChatMessage(h.role, h.content));
}

function refreshDashboard() {
  loadSummary();
  loadTransactions();
}

refreshDashboard();
loadChatHistory();
