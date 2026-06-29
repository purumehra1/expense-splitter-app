"""
Expense Splitter — a Streamlit app for splitting shared group expenses.

No API keys, no external services. All state lives in st.session_state and can
be exported/imported as JSON so a trip's data survives a browser refresh.

Sections
--------
1. Add expense ... who paid, how much, split equally / by shares / exact
2. Expenses ...... running list with totals; delete any entry
3. Balances ...... net balances + minimal who-pays-whom transfers
4. Insights ...... charts: spend by category, by person, over time
5. Data .......... export / import the whole group as JSON / CSV
"""

from __future__ import annotations

import json
from datetime import date, datetime
from io import StringIO

import pandas as pd
import streamlit as st

CATEGORIES = [
    "🍽️ Food & Drink",
    "🏨 Accommodation",
    "🚕 Transport",
    "🎟️ Activities",
    "🛒 Groceries",
    "🛍️ Shopping",
    "💊 Health",
    "📦 Other",
]

SPLIT_EQUAL = "Split equally"
SPLIT_SHARES = "By shares (weights)"
SPLIT_EXACT = "Exact amounts"

CURRENCIES = [
    ("USD ($)", "$"),
    ("EUR (€)", "€"),
    ("GBP (£)", "£"),
    ("INR (₹)", "₹"),
    ("JPY (¥)", "¥"),
    ("AUD (A$)", "A$"),
    ("CAD (C$)", "C$"),
]


def init_state() -> None:
    ss = st.session_state
    ss.setdefault("group_name", "My Trip")
    ss.setdefault("currency_symbol", "$")
    ss.setdefault("members", [])
    ss.setdefault("expenses", [])
    ss.setdefault("_next_id", 1)


def load_demo() -> None:
    """Populate session state with a believable sample trip."""
    ss = st.session_state
    ss.group_name = "Goa Weekend 🏖️"
    ss.currency_symbol = "₹"
    ss.members = ["Aisha", "Ben", "Chen", "Diya"]
    ss._next_id = 1
    ss.expenses = []

    parasail = dict([('Aisha', 1), ('Ben', 1), ('Chen', 0), ('Diya', 1)])
    spa = dict([('Aisha', 2500), ('Ben', 0), ('Chen', 0), ('Diya', 2500)])

    samples = [
        ("2026-06-12", "Flights", "🚕 Transport", "Aisha", 18000, SPLIT_EQUAL, None),
        ("2026-06-12", "Beach villa (2 nights)", "🏨 Accommodation", "Ben", 24000, SPLIT_EQUAL, None),
        ("2026-06-12", "Welcome dinner", "🍽️ Food & Drink", "Chen", 4800, SPLIT_EQUAL, None),
        ("2026-06-13", "Scooter rentals", "🚕 Transport", "Diya", 2400, SPLIT_EQUAL, None),
        ("2026-06-13", "Parasailing", "🎟️ Activities", "Aisha", 6000, SPLIT_SHARES, parasail),
        ("2026-06-13", "Lunch shack", "🍽️ Food & Drink", "Ben", 3200, SPLIT_EQUAL, None),
        ("2026-06-13", "Groceries & beer", "🛒 Groceries", "Chen", 2600, SPLIT_EQUAL, None),
        ("2026-06-14", "Spa (Diya + Aisha)", "💊 Health", "Diya", 5000, SPLIT_EXACT, spa),
        ("2026-06-14", "Souvenirs", "🛍️ Shopping", "Aisha", 1800, SPLIT_EQUAL, None),
        ("2026-06-14", "Farewell seafood", "🍽️ Food & Drink", "Ben", 5600, SPLIT_EQUAL, None),
    ]

    for d, desc, cat, payer, amt, method, raw in samples:
        split = dict((m, 1) for m in ss.members) if method == SPLIT_EQUAL else raw
        add_expense(d, desc, cat, payer, float(amt), method, split, rerun=False)


def add_expense(d, desc, category, payer, amount, method, split_input, rerun=True):
    """Compute each member's share and store the expense."""
    ss = st.session_state
    shares = compute_shares(amount, method, split_input, ss.members)
    record = dict(
        id=ss._next_id,
        date=str(d),
        description=desc,
        category=category,
        payer=payer,
        amount=round(float(amount), 2),
        method=method,
        shares=shares,
    )
    ss.expenses.append(record)
    ss._next_id += 1
    if rerun:
        st.rerun()


def compute_shares(amount, method, split_input, members) -> dict:
    """Return mapping of member to share of this expense, summing to amount."""
    amount = float(amount)
    if method == SPLIT_EQUAL:
        participants = [m for m in members if split_input.get(m, 1)]
        if not participants:
            participants = list(members)
        base = round(amount / len(participants), 2)
        shares = dict((m, 0.0) for m in members)
        for m in participants:
            shares[m] = base
        drift = round(amount - sum(shares.values()), 2)
        shares[participants[0]] = round(shares[participants[0]] + drift, 2)
        return shares

    if method == SPLIT_SHARES:
        weights = dict((m, max(0.0, float(split_input.get(m, 0)))) for m in members)
        total_w = sum(weights.values())
        if total_w == 0:
            return dict((m, 0.0) for m in members)
        shares = dict((m, round(amount * w / total_w, 2)) for m, w in weights.items())
        nonzero = [m for m in members if weights[m] > 0]
        drift = round(amount - sum(shares.values()), 2)
        shares[nonzero[0]] = round(shares[nonzero[0]] + drift, 2)
        return shares

    # Exact amounts
    return dict((m, round(float(split_input.get(m, 0)), 2)) for m in members)


def delete_expense(exp_id: int) -> None:
    ss = st.session_state
    ss.expenses = [e for e in ss.expenses if e["id"] != exp_id]
    st.rerun()


def net_balances() -> dict:
    """Positive => person is owed money; negative => person owes money."""
    ss = st.session_state
    bal = dict((m, 0.0) for m in ss.members)
    for e in ss.expenses:
        bal[e["payer"]] = bal.get(e["payer"], 0.0) + e["amount"]
        for m, share in e["shares"].items():
            bal[m] = bal.get(m, 0.0) - share
    return dict((m, round(v, 2)) for m, v in bal.items())


def settle_up(balances: dict):
    """Greedy minimal-transfer settlement. Returns list of (frm, to, amount)."""
    creditors = sorted(
        [[m, v] for m, v in balances.items() if v > 0.005],
        key=lambda x: -x[1],
    )
    debtors = sorted(
        [[m, -v] for m, v in balances.items() if v < -0.005],
        key=lambda x: -x[1],
    )
    transfers = []
    i = j = 0
    while i < len(debtors) and j < len(creditors):
        d_name, d_amt = debtors[i]
        c_name, c_amt = creditors[j]
        pay = round(min(d_amt, c_amt), 2)
        if pay > 0:
            transfers.append((d_name, c_name, pay))
        debtors[i][1] = round(d_amt - pay, 2)
        creditors[j][1] = round(c_amt - pay, 2)
        if debtors[i][1] <= 0.005:
            i += 1
        if creditors[j][1] <= 0.005:
            j += 1
    return transfers


def export_payload() -> str:
    ss = st.session_state
    payload = dict(
        group_name=ss.group_name,
        currency_symbol=ss.currency_symbol,
        members=ss.members,
        expenses=ss.expenses,
        exported_at=datetime.now().isoformat(timespec="seconds"),
    )
    return json.dumps(payload, indent=2, ensure_ascii=False)


def import_payload(raw: str):
    try:
        data = json.loads(raw)
        ss = st.session_state
        ss.group_name = data.get("group_name", "Imported Group")
        ss.currency_symbol = data.get("currency_symbol", "$")
        ss.members = list(data.get("members", []))
        ss.expenses = list(data.get("expenses", []))
        ss._next_id = max([e["id"] for e in ss.expenses], default=0) + 1
        return True, "Loaded '%s' with %d expenses." % (ss.group_name, len(ss.expenses))
    except Exception as exc:  # noqa: BLE001
        return False, "Could not import: %s" % exc


def fmt(amount: float) -> str:
    return "%s%s" % (st.session_state.currency_symbol, format(float(amount), ",.2f"))


def sidebar():
    ss = st.session_state
    with st.sidebar:
        st.header("⚙️ Group settings")
        ss.group_name = st.text_input("Group / trip name", ss.group_name)

        labels = [lab for lab, _ in CURRENCIES]
        cur_label = st.selectbox("Currency", labels,
                                 index=_currency_index(ss.currency_symbol))
        ss.currency_symbol = dict(CURRENCIES)[cur_label]

        st.divider()
        st.subheader("👥 Members")
        new_member = st.text_input("Add a member", key="new_member_input",
                                   placeholder="Name…")
        c1, c2 = st.columns(2)
        if c1.button("➕ Add", use_container_width=True):
            name = new_member.strip()
            if not name:
                st.warning("Enter a name first.")
            elif name in ss.members:
                st.warning("%s is already in the group." % name)
            else:
                ss.members.append(name)
                st.rerun()
        if c2.button("🎲 Demo trip", use_container_width=True,
                     help="Load a sample Goa weekend"):
            load_demo()
            st.rerun()

        for m in list(ss.members):
            row = st.columns([4, 1])
            row[0].write("• %s" % m)
            if row[1].button("✕", key="del_member_%s" % m, help="Remove %s" % m):
                _remove_member(m)

        st.divider()
        if st.button("🗑️ Reset everything", use_container_width=True):
            for k in ["group_name", "currency_symbol", "members",
                      "expenses", "_next_id"]:
                ss.pop(k, None)
            init_state()
            st.rerun()


def _currency_index(symbol: str) -> int:
    for i, pair in enumerate(CURRENCIES):
        if pair[1] == symbol:
            return i
    return 0


def _remove_member(name: str) -> None:
    ss = st.session_state
    involved = any(
        e["payer"] == name or e["shares"].get(name, 0)
        for e in ss.expenses
    )
    if involved:
        st.sidebar.error("Can't remove %s: they appear in existing expenses." % name)
        return
    ss.members = [m for m in ss.members if m != name]
    st.rerun()


def tab_add_expense():
    ss = st.session_state
    st.subheader("➕ Add an expense")

    if len(ss.members) < 1:
        st.info("Add at least one member in the sidebar to start.")
        return

    with st.form("add_expense_form", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 1, 1])
        desc = c1.text_input("Description", placeholder="Dinner, taxi, hotel…")
        amount = c2.number_input("Amount", min_value=0.0, step=10.0, format="%.2f")
        exp_date = c3.date_input("Date", value=date.today())

        c4, c5 = st.columns([1, 1])
        category = c4.selectbox("Category", CATEGORIES)
        payer = c5.selectbox("Paid by", ss.members)

        method = st.radio("How to split?",
                          [SPLIT_EQUAL, SPLIT_SHARES, SPLIT_EXACT],
                          horizontal=True)

        split_input = dict()
        ncols = min(4, len(ss.members)) or 1
        if method == SPLIT_EQUAL:
            st.caption("Untick anyone who didn't share this expense.")
            cols = st.columns(ncols)
            for i, m in enumerate(ss.members):
                included = cols[i % ncols].checkbox(m, value=True, key="eq_%s" % m)
                split_input[m] = 1 if included else 0
        elif method == SPLIT_SHARES:
            st.caption("Set a weight per person (e.g. 2 = double share).")
            cols = st.columns(ncols)
            for i, m in enumerate(ss.members):
                split_input[m] = cols[i % ncols].number_input(
                    m, min_value=0.0, value=1.0, step=1.0, key="sh_%s" % m)
        else:  # exact amounts
            st.caption("Enter the exact amount each person owes.")
            cols = st.columns(ncols)
            for i, m in enumerate(ss.members):
                split_input[m] = cols[i % ncols].number_input(
                    m, min_value=0.0, value=0.0, step=10.0, key="ex_%s" % m)

        submitted = st.form_submit_button("Add expense", type="primary",
                                          use_container_width=True)

    if submitted:
        ok, msg = _validate_expense(desc, amount, method, split_input)
        if not ok:
            st.error(msg)
        else:
            add_expense(exp_date, desc.strip(), category, payer,
                        amount, method, split_input)


def _validate_expense(desc, amount, method, split_input):
    if not desc.strip():
        return False, "Give the expense a description."
    if amount <= 0:
        return False, "Amount must be greater than zero."
    if method == SPLIT_EQUAL and not any(split_input.values()):
        return False, "Select at least one person to split with."
    if method == SPLIT_SHARES and sum(split_input.values()) <= 0:
        return False, "Total of weights must be greater than zero."
    if method == SPLIT_EXACT:
        total = round(sum(split_input.values()), 2)
        if abs(total - round(amount, 2)) > 0.01:
            return False, ("Exact amounts add up to %s, but the expense is %s."
                           % (fmt(total), fmt(amount)))
    return True, ""


def tab_expense_list():
    ss = st.session_state
    st.subheader("🧾 Expenses")
    if not ss.expenses:
        st.info("No expenses yet. Add one in the Add expense tab.")
        return

    total = sum(e["amount"] for e in ss.expenses)
    c1, c2, c3 = st.columns(3)
    c1.metric("Total spent", fmt(total))
    c2.metric("Expenses", len(ss.expenses))
    per_head = total / len(ss.members) if ss.members else 0
    c3.metric("Avg / person", fmt(per_head))

    st.divider()
    for e in sorted(ss.expenses, key=lambda x: x["date"], reverse=True):
        with st.container(border=True):
            top = st.columns([3, 2, 2, 1])
            top[0].markdown("**%s**  \n%s" % (e["description"], e["category"]))
            top[1].markdown("%s  \nby **%s**" % (fmt(e["amount"]), e["payer"]))
            top[2].markdown("%s  \n_%s_" % (e["date"], e["method"]))
            if top[3].button("🗑️", key="del_exp_%s" % e["id"],
                             help="Delete this expense"):
                delete_expense(e["id"])
            shares_txt = " · ".join(
                "%s: %s" % (m, fmt(v)) for m, v in e["shares"].items() if v)
            st.caption("Split → %s" % shares_txt)


def tab_balances():
    ss = st.session_state
    st.subheader("⚖️ Balances & settle up")
    if not ss.expenses:
        st.info("Add some expenses to see who owes whom.")
        return

    balances = net_balances()

    st.markdown("#### Net position")
    ncols = min(4, len(ss.members)) or 1
    cols = st.columns(ncols)
    for i, (m, v) in enumerate(balances.items()):
        with cols[i % ncols]:
            if v > 0.005:
                st.metric(m, fmt(v), "is owed", delta_color="normal")
            elif v < -0.005:
                st.metric(m, fmt(abs(v)), "owes", delta_color="inverse")
            else:
                st.metric(m, fmt(0), "settled", delta_color="off")

    st.divider()
    st.markdown("#### Suggested transfers")
    st.caption("The fewest payments needed to settle everyone up.")
    transfers = settle_up(balances)
    if not transfers:
        st.success("🎉 Everyone is settled up — nothing to pay!")
    else:
        for frm, to, amt in transfers:
            st.markdown("- **%s** pays **%s** &nbsp; → &nbsp; **%s**"
                        % (frm, to, fmt(amt)))
        st.divider()
        settle_df = pd.DataFrame(transfers, columns=["From", "To", "Amount"])
        settle_df["Amount"] = settle_df["Amount"].map(fmt)
        st.dataframe(settle_df, use_container_width=True, hide_index=True)


def tab_insights():
    ss = st.session_state
    st.subheader("📊 Insights")
    if not ss.expenses:
        st.info("Add some expenses to unlock charts.")
        return

    df = pd.DataFrame(ss.expenses)
    df["date"] = pd.to_datetime(df["date"])

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Spend by category**")
        by_cat = df.groupby("category")["amount"].sum().sort_values(ascending=False)
        st.bar_chart(by_cat)
    with c2:
        st.markdown("**Paid by each person**")
        by_payer = df.groupby("payer")["amount"].sum().sort_values(ascending=False)
        st.bar_chart(by_payer)

    st.markdown("**Spending over time (cumulative)**")
    daily = df.groupby("date")["amount"].sum().sort_index()
    st.area_chart(daily.cumsum())

    st.markdown("**Fair share vs. actually paid**")
    balances = net_balances()
    paid = df.groupby("payer")["amount"].sum()
    rows = []
    for m in ss.members:
        owed_share = sum(e["shares"].get(m, 0) for e in ss.expenses)
        rows.append(dict(
            Member=m,
            Paid=round(float(paid.get(m, 0)), 2),
            Fair_share=round(owed_share, 2),
            Net=balances.get(m, 0),
        ))
    comp = pd.DataFrame(rows).set_index("Member")
    comp.columns = ["Paid", "Fair share", "Net"]
    st.bar_chart(comp[["Paid", "Fair share"]])
    fmt_map = dict([("Paid", fmt), ("Fair share", fmt), ("Net", fmt)])
    st.dataframe(comp.style.format(fmt_map), use_container_width=True)


def tab_data():
    ss = st.session_state
    st.subheader("💾 Data")

    st.markdown("#### Export")
    st.caption("Download your whole group as a JSON file you can re-import later.")
    payload = export_payload()
    fname = "%s_expenses.json" % ss.group_name.lower().replace(" ", "_")
    st.download_button("⬇️ Download JSON", payload, file_name=fname,
                       mime="application/json", use_container_width=True)

    if ss.expenses:
        flat = []
        for e in ss.expenses:
            flat.append(dict(
                date=e["date"],
                description=e["description"],
                category=e["category"],
                payer=e["payer"],
                amount=e["amount"],
                method=e["method"],
            ))
        csv = pd.DataFrame(flat).to_csv(index=False)
        st.download_button("⬇️ Download CSV (expenses)", csv,
                           file_name=fname.replace(".json", ".csv"),
                           mime="text/csv", use_container_width=True)

    st.divider()
    st.markdown("#### Import")
    st.caption("Restore a previously exported group. This replaces current data.")
    up = st.file_uploader("Upload a group JSON", type=["json"])
    if up is not None:
        raw = StringIO(up.getvalue().decode("utf-8")).read()
        if st.button("📥 Import this file", type="primary"):
            ok, msg = import_payload(raw)
            (st.success if ok else st.error)(msg)
            if ok:
                st.rerun()


def main():
    st.set_page_config(page_title="Expense Splitter", page_icon="💸", layout="wide")
    init_state()

    st.title("💸 Expense Splitter")
    st.caption("**%s** · %d members · %d expenses"
               % (st.session_state.group_name,
                  len(st.session_state.members),
                  len(st.session_state.expenses)))

    sidebar()

    tabs = st.tabs(["➕ Add expense", "🧾 Expenses", "⚖️ Balances",
                    "📊 Insights", "💾 Data"])
    with tabs[0]:
        tab_add_expense()
    with tabs[1]:
        tab_expense_list()
    with tabs[2]:
        tab_balances()
    with tabs[3]:
        tab_insights()
    with tabs[4]:
        tab_data()


if __name__ == "__main__":
    main()
