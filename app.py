import pandas as pd
import streamlit as st

# --- PAGE CONFIG ---
st.set_page_config(
    page_title="Houston Port & Drayage Command Center",
    page_icon="🚢",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- CUSTOM TABLET-FRIENDLY STYLING ---
st.markdown(
    """
    <style>
        /* Maximize screen space on tablets */
        .block-container {
            padding-top: 1.2rem;
            padding-bottom: 1rem;
            padding-left: 1.5rem;
            padding-right: 1.5rem;
        }
        /* Card styling for top KPIs */
        div[data-testid="stMetric"] {
            background-color: #1E2530;
            border: 1px solid #30394A;
            padding: 14px 18px;
            border-radius: 10px;
        }
        /* Larger touch targets for dropdowns & tabs */
        div[data-baseweb="select"] > div {
            min-height: 46px;
            font-size: 16px;
        }
        button[data-baseweb="tab"] {
            font-size: 16px;
            padding: 10px 18px;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# --- LOAD DATA ---
@st.cache_data
def load_data():
    df_risk = pd.read_csv("out_detention_risk.csv")
    df_recon = pd.read_csv("out_invoice_reconciliation.csv")
    df_kpi = pd.read_csv("out_kpi_banner.csv")
    return df_risk, df_recon, df_kpi


try:
    df_risk, df_recon, df_kpi = load_data()
except FileNotFoundError:
    st.error(
        "Missing CSV files. Run `python build_demo_data.py` first to generate `out_detention_risk.csv`, `out_invoice_reconciliation.csv`, and `out_kpi_banner.csv`."
    )
    st.stop()

as_of_date = df_kpi["as_of_date"].iloc[0]

# --- HEADER & TOUCH FILTERS ---
header_col, filter_col1, filter_col2 = st.columns([2.2, 1, 1])

with header_col:
    st.markdown("### 🚢 Port & Drayage Profit-Leakage Command Center")
    st.caption(f"Live Terminal & Dispatch Reconciliation | Snapshot: **{as_of_date}** | Port of Houston")

with filter_col1:
    terminals = ["All Terminals"] + sorted(df_risk["terminal"].dropna().unique().tolist())
    selected_terminal = st.selectbox("Terminal Filter", terminals)

with filter_col2:
    customers = ["All Customers"] + sorted(df_risk["customer_name"].dropna().unique().tolist())
    selected_customer = st.selectbox("Customer Filter", customers)

# --- APPLY FILTERS ---
filtered_risk = df_risk.copy()
filtered_recon = df_recon.copy()

if selected_terminal != "All Terminals":
    filtered_risk = filtered_risk[filtered_risk["terminal"] == selected_terminal]
    filtered_recon = filtered_recon[filtered_recon["terminal"] == selected_terminal]

if selected_customer != "All Customers":
    filtered_risk = filtered_risk[filtered_risk["customer_name"] == selected_customer]
    filtered_recon = filtered_recon[filtered_recon["customer_name"] == selected_customer]

# --- DYNAMIC KPI CALCULATIONS ---
containers_at_risk = int((filtered_risk["days_to_lfd"] <= 2).sum())
projected_exposure = float(filtered_risk["projected_48h_exposure"].sum())
unbilled_leakage = float(filtered_recon["unbilled_revenue_leakage"].sum())
missing_pods = int((~filtered_recon["pod_uploaded"]).sum())

# --- TOP BANNER: 4 KPI CARDS ---
k1, k2, k3, k4 = st.columns(4)
k1.metric(
    label="⚠️ Containers at Risk (≤48h)",
    value=f"{containers_at_risk} Boxes",
    delta="Needs Gate Action",
    delta_color="inverse",
)
k2.metric(
    label="💸 Projected Detention Exposure",
    value=f"${projected_exposure:,.2f}",
    delta="48-Hr Window",
    delta_color="inverse",
)
k3.metric(
    label="🧾 Unbilled Revenue & Accessorials",
    value=f"${unbilled_leakage:,.2f}",
    delta="Ready to Recover",
    delta_color="normal",
)
k4.metric(
    label="📄 Missing POD Holds",
    value=f"{missing_pods} Moves",
    delta="Auto-Blocked Billing",
    delta_color="off",
)

st.divider()

# --- MIDDLE SECTION: DETENTION TABLE (LEFT) + LEAKAGE CHART (RIGHT) ---
left_col, right_col = st.columns([1.45, 1])

with left_col:
    st.subheader("⏱️ Live Demurrage & Last Free Day (LFD) Countdown")

    display_risk = filtered_risk[
        [
            "container_id",
            "terminal",
            "steamship_line",
            "lfd_date",
            "gate_status",
            "daily_demurrage_rate",
            "alert_tier",
        ]
    ].copy()

    display_risk.columns = [
        "Container #",
        "Terminal",
        "Line",
        "LFD",
        "Status",
        "Daily Rate",
        "Priority",
    ]

    def highlight_alert(row):
        if "CRITICAL" in str(row["Priority"]):
            return ["background-color: rgba(220, 53, 69, 0.25)"] * len(row)
        elif "WARNING" in str(row["Priority"]):
            return ["background-color: rgba(255, 193, 7, 0.22)"] * len(row)
        return [""] * len(row)

    styled_risk = display_risk.style.apply(highlight_alert, axis=1).format(
        {"Daily Rate": "${:,.2f}"}
    )

    st.dataframe(
        styled_risk,
        use_container_width=True,
        hide_index=True,
        height=290,
    )

with right_col:
    st.subheader("📊 Margin Leakage by Root Cause")

    # Aggregate leakage categories from filtered data
    wait_leakage = float(
        filtered_recon.loc[filtered_recon["billed_status"] != "Invoiced", "earned_wait_fee"].sum()
    )
    split_leakage = float(
        filtered_recon.loc[filtered_recon["billed_status"] != "Invoiced", "earned_split_fee"].sum()
    )
    unbilled_base = float(
        filtered_recon.loc[filtered_recon["billed_status"] == "Unbilled", "base_dray_rate"].sum()
    )

    chart_df = pd.DataFrame(
        {
            "Leakage Category": [
                "Demurrage Exposure (48h)",
                "Unbilled Base Moves",
                "Missed Driver Wait Time",
                "Missed Chassis Splits",
            ],
            "Amount ($)": [
                projected_exposure,
                unbilled_base,
                wait_leakage,
                split_leakage,
            ],
        }
    ).set_index("Leakage Category")

    st.bar_chart(chart_df, horizontal=True, color="#FF6B4A", height=255)

st.divider()

# --- BOTTOM SECTION: DISPATCH-TO-INVOICE RECONCILIATION PIPELINE ---
st.subheader("🔄 Automated Dispatch-to-Invoice Reconciliation Pipeline")

p1, p2, p3 = st.columns(3)
total_moves = len(filtered_recon)
exception_moves = int((filtered_recon["pipeline_stage"] != "Reconciled").sum())
clean_moves = total_moves - exception_moves

p1.info(f"**1. Raw Feeds Ingested:** {total_moves} ELD + Port Moves Synced")
p2.warning(f"**2. Exceptions Flagged:** {exception_moves} Moves Held for Missing POD / Unbilled Fees")
p3.success(f"**3. ERP / QuickBooks Ready:** {clean_moves} Verified Moves Reconciled")

recon_display = filtered_recon[
    [
        "move_id",
        "container_id",
        "customer_name",
        "driver_name",
        "billable_wait_hours",
        "unbilled_revenue_leakage",
        "pipeline_stage",
    ]
].copy()

recon_display.columns = [
    "Move ID",
    "Container #",
    "Customer",
    "Driver",
    "Billable Wait (Hrs)",
    "Recoverable ($)",
    "Pipeline Status",
]

st.dataframe(
    recon_display.style.format(
        {
            "Billable Wait (Hrs)": "{:.1f}",
            "Recoverable ($)": "${:,.2f}",
        }
    ),
    use_container_width=True,
    hide_index=True,
    height=230,
)
