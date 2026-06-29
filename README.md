# 💸 Expense Splitter

A friendly Streamlit app for splitting shared group expenses — trips, flatmates,
dinners — and figuring out the **fewest payments** needed to settle everyone up.

No API keys, no accounts, no database. Everything runs locally in your browser
session, and you can export/import a whole group as a JSON file.

---

## ✨ Features

- **Group setup** — name your trip, pick a currency, add/remove members, or load
  a one-click **demo trip** (a sample Goa weekend).
- **Flexible splitting** — split each expense three ways:
  - **Equally** (with the option to exclude anyone who sat it out)
  - **By shares / weights** (e.g. someone takes a double portion)
  - **Exact amounts** (validated to add up to the total)
- **Balances & settle up** — net position per person plus a greedy
  **minimal-transfer** settlement: who pays whom, in the fewest payments.
- **Insights** — charts for spend by category, spend per person, cumulative
  spending over time, and a *fair-share vs. actually-paid* comparison.
- **Data** — export the group to JSON or CSV, and re-import the JSON later.

## 🗂️ Sections (tabs)

1. **➕ Add expense** — record who paid, how much, and how to split it.
2. **🧾 Expenses** — running list with totals; delete any entry.
3. **⚖️ Balances** — net balances and suggested settlement transfers.
4. **📊 Insights** — charts and per-person breakdowns.
5. **💾 Data** — export / import.

## 🚀 Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

**Tip:** click **🎲 Demo trip** in the sidebar to instantly load sample data and
explore every tab.

## 🧮 How settlement works

Each expense adds the full amount to the payer's balance and subtracts each
person's share. The result is a **net balance** per member (positive = owed,
negative = owes). The settle-up engine repeatedly matches the biggest debtor
with the biggest creditor, producing a small set of transfers that zero
everyone out. Rounding drift is absorbed on the first participant so shares
always sum exactly to the expense total.

## 📦 Requirements

- Python 3.9+
- streamlit, pandas (see requirements.txt)

## 📝 Notes

- Data lives in Streamlit's session state. Use the **Data** tab to export before
  closing if you want to keep a trip.
- A member can't be removed while they still appear in an expense — delete or
  reassign those expenses first.
