import datetime as dt
import time

import pandas as pd
import streamlit as st
from nselib import capital_market

st.set_page_config(page_title="NSE Stock Screener", page_icon="📈", layout="wide")

st.markdown("""
<style>
.stApp { background: #ffffff; color: #172033; }
[data-testid="stHeader"] { background: #ffffff; }
[data-testid="stMetric"] { background: #f7fafc; border: 1px solid #e5eaf0; padding: 12px; border-radius: 12px; }
.top15 { background: #e7f8ec; border-left: 5px solid #16a34a; padding: 10px 14px; border-radius: 8px; }
[data-testid="stDataFrame"] { border: 1px solid #e5eaf0; border-radius: 10px; }
</style>
""", unsafe_allow_html=True)

st.title("📈 NSE Stock Screener")
st.caption("NSE cash-market equities · Daily-data momentum and volume scanner")

@st.cache_data(ttl=3600, show_spinner=False)
def load_bhavcopy(date_text: str):
    """Fetch one official NSE cash-market bhavcopy through nselib."""
    try:
        # Prefer the current NSE CM-UDiFF bhavcopy; fall back to legacy delivery bhavcopy.
        try:
            df = capital_market.bhav_copy_equities(trade_date=date_text)
        except Exception:
            df = capital_market.bhav_copy_with_delivery(trade_date=date_text)
        if df is None or df.empty:
            return pd.DataFrame()
        df.columns = [str(c).strip().upper() for c in df.columns]
        aliases = {
            "TCKRSYMB": "SYMBOL", "SCTYSRS": "SERIES",
            "CLSPRIC": "CLOSE_PRICE", "OPNPRIC": "OPEN_PRICE",
            "HGHPRIC": "HIGH_PRICE", "LWPRIC": "LOW_PRICE",
            "TTLTRADGVOL": "TTL_TRD_QNTY", "PRVSCLSGPRIC": "PREV_CLOSE",
            "TRDDT": "TRADE_DATE"
        }
        return df.rename(columns={k: v for k, v in aliases.items() if k in df.columns})
    except Exception:
        return pd.DataFrame()

@st.cache_data(ttl=3600, show_spinner=False)
def load_history(days: int):
    # NSE publishes bhavcopy on trading days. Weekends/holidays are skipped on failure.
    dates = pd.bdate_range(end=dt.date.today(), periods=days)
    frames = []
    progress = st.progress(0, text="Loading NSE daily bhavcopy history…")
    for i, date in enumerate(dates):
        date_text = date.strftime("%d-%m-%Y")
        frame = load_bhavcopy(date_text)
        if not frame.empty:
            frame["SNAPSHOT_DATE"] = pd.Timestamp(date.date())
            frames.append(frame)
        progress.progress((i + 1) / len(dates), text=f"Checking NSE data: {date_text}")
        time.sleep(0.12)
    progress.empty()
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)

def numeric(df, col):
    if col not in df.columns:
        return pd.Series(float("nan"), index=df.index)
    return pd.to_numeric(df[col].astype(str).str.replace(",", "", regex=False), errors="coerce")

with st.sidebar:
    st.header("Scanner settings")
    scanner = st.selectbox("Scanner", [
        "All NSE equities", "Price movers", "Volume spike", "Strong momentum",
        "Weekly upmove", "Monthly upmove", "Quarterly upmove", "BTST watchlist"
    ])
    min_price, max_price = st.slider("Price range (₹)", 1, 10000, (100, 2000))
    min_change = st.slider("Minimum price change (%)", -20.0, 20.0, 1.0, 0.5)
    min_volume_ratio = st.slider("Minimum volume vs prior day", 0.5, 5.0, 1.5, 0.1)
    history_days = st.selectbox("History depth", [25, 45, 70], index=2)
    symbol_filter = st.text_input("Find symbol", placeholder="e.g. RELIANCE")
    refresh = st.button("↻ Refresh NSE data", use_container_width=True)
    if refresh:
        st.cache_data.clear()
        st.rerun()

st.info("Data is based on NSE daily bhavcopy. The first history load can take time; NSE holidays and temporary access limits may leave gaps.")

with st.spinner("Scanning NSE equity universe…"):
    history = load_history(history_days)

if history.empty:
    st.error("NSE bhavcopy data could not be loaded. Try again later; NSE may temporarily limit automated requests.")
    st.stop()

required = ["SYMBOL", "SERIES", "CLOSE_PRICE", "TTL_TRD_QNTY"]
missing = [c for c in required if c not in history.columns]
if missing:
    st.error("Unexpected NSE bhavcopy format. Missing columns: " + ", ".join(missing))
    st.stop()

history = history[history["SERIES"].astype(str).str.upper().eq("EQ")].copy()
history["CLOSE"] = numeric(history, "CLOSE_PRICE")
history["VOLUME"] = numeric(history, "TTL_TRD_QNTY")
history["OPEN"] = numeric(history, "OPEN_PRICE")
history["HIGH"] = numeric(history, "HIGH_PRICE")
history["LOW"] = numeric(history, "LOW_PRICE")
history = history.dropna(subset=["SYMBOL", "CLOSE", "VOLUME"])
history = history.sort_values("SNAPSHOT_DATE")

dates = sorted(history["SNAPSHOT_DATE"].dropna().unique())
if len(dates) < 2:
    st.warning("Only one valid NSE trading session was returned. Momentum comparisons need more daily sessions.")
    st.stop()

latest_date = dates[-1]
latest = history[history["SNAPSHOT_DATE"].eq(latest_date)].copy()
# The NSE bhavcopy may already contain PREV_CLOSE. Drop it before merging
# yesterday's actual CLOSE, otherwise pandas creates PREV_CLOSE_x and _y.
latest = latest.drop(columns=["PREV_CLOSE"], errors="ignore")
prev = history[history["SNAPSHOT_DATE"].eq(dates[-2])][["SYMBOL", "CLOSE", "VOLUME"]].rename(
    columns={"CLOSE": "PREV_CLOSE", "VOLUME": "PREV_VOLUME"})
data = latest.merge(prev, on="SYMBOL", how="left")

def reference_close(offset):
    if len(dates) <= offset:
        return pd.DataFrame(columns=["SYMBOL", f"CLOSE_{offset}"])
    ref_date = dates[-(offset + 1)]
    return history[history["SNAPSHOT_DATE"].eq(ref_date)][["SYMBOL", "CLOSE"]].rename(
        columns={"CLOSE": f"CLOSE_{offset}"})

for label, offset in [("WEEK", 5), ("MONTH", 21), ("QUARTER", 63)]:
    ref = reference_close(offset)
    data = data.merge(ref, on="SYMBOL", how="left")
    col = f"CLOSE_{offset}"
    data[f"{label}_CHANGE_%"] = (data["CLOSE"] / data[col] - 1) * 100

data["CHANGE_%"] = (data["CLOSE"] / data["PREV_CLOSE"] - 1) * 100
data["VOLUME_RATIO"] = data["VOLUME"] / data["PREV_VOLUME"].replace(0, pd.NA)
data["DAY_RANGE_POSITION_%"] = (data["CLOSE"] - data["LOW"]) / (data["HIGH"] - data["LOW"]).replace(0, pd.NA) * 100
data["VALUE_LAKH"] = data["CLOSE"] * data["VOLUME"] / 100000
data = data.dropna(subset=["CHANGE_%"])
data = data[(data["CLOSE"] >= min_price) & (data["CLOSE"] <= max_price)]

if scanner == "Price movers":
    result = data[data["CHANGE_%"] >= min_change].sort_values("CHANGE_%", ascending=False)
elif scanner == "Volume spike":
    result = data[(data["VOLUME_RATIO"] >= min_volume_ratio) & (data["CHANGE_%"] > 0)].sort_values("VOLUME_RATIO", ascending=False)
elif scanner == "Strong momentum":
    result = data[(data["CHANGE_%"] >= min_change) & (data["VOLUME_RATIO"] >= min_volume_ratio)].sort_values(["CHANGE_%", "VOLUME_RATIO"], ascending=False)
elif scanner == "Weekly upmove":
    result = data[data["WEEK_CHANGE_%"] > 0].sort_values("WEEK_CHANGE_%", ascending=False)
elif scanner == "Monthly upmove":
    result = data[data["MONTH_CHANGE_%"] > 0].sort_values("MONTH_CHANGE_%", ascending=False)
elif scanner == "Quarterly upmove":
    result = data[data["QUARTER_CHANGE_%"] > 0].sort_values("QUARTER_CHANGE_%", ascending=False)
elif scanner == "BTST watchlist":
    result = data[(data["CHANGE_%"] > 0) & (data["VOLUME_RATIO"] >= min_volume_ratio) &
                  (data["DAY_RANGE_POSITION_%"] >= 70)].sort_values(
                      ["CHANGE_%", "VOLUME_RATIO"], ascending=False)
else:
    result = data.sort_values("CHANGE_%", ascending=False)

if symbol_filter.strip():
    result = result[result["SYMBOL"].str.contains(symbol_filter.strip().upper(), na=False)]

c1, c2, c3, c4 = st.columns(4)
c1.metric("NSE EQ stocks scanned", f"{len(data):,}")
c2.metric("Matches", f"{len(result):,}")
c3.metric("Latest session", pd.Timestamp(latest_date).strftime("%d %b %Y"))
c4.metric("Top 15", f"{min(15, len(result)):,}")

st.markdown('<div class="top15"><b>TOP 15 — PRIORITY WATCHLIST</b><br>Green-highlighted rows are the highest-ranked matches for the selected scanner.</div>', unsafe_allow_html=True)

columns = ["SYMBOL", "CLOSE", "CHANGE_%", "VOLUME", "VOLUME_RATIO",
           "WEEK_CHANGE_%", "MONTH_CHANGE_%", "QUARTER_CHANGE_%", "DAY_RANGE_POSITION_%", "VALUE_LAKH"]
available = [c for c in columns if c in result.columns]
display = result[available].copy().reset_index(drop=True)
display.insert(0, "RANK", range(1, len(display) + 1))
display = display.rename(columns={
    "CLOSE": "PRICE ₹", "CHANGE_%": "DAY %", "VOLUME": "VOLUME",
    "VOLUME_RATIO": "VOL VS PREV", "WEEK_CHANGE_%": "WEEK %", "MONTH_CHANGE_%": "MONTH %",
    "QUARTER_CHANGE_%": "QUARTER %", "DAY_RANGE_POSITION_%": "CLOSE IN DAY RANGE %",
    "VALUE_LAKH": "TRADED VALUE ₹ LAKH"
})
st.dataframe(
    display.head(15).style.format(precision=2).map(
        lambda _: "background-color: #d9f7e2; color: #14532d; font-weight: 600;",
        subset=pd.IndexSlice[:14, :]
    ),
    use_container_width=True, hide_index=True, height=570
)
if len(display) > 15:
    with st.expander(f"Show remaining {len(display) - 15} results"):
        st.dataframe(display.iloc[15:].style.format(precision=2), use_container_width=True, hide_index=True)

csv = display.to_csv(index=False).encode("utf-8")
st.download_button("⬇ Download scan as CSV", csv, "nse_screener_results.csv", "text/csv")
st.caption("BTST is a daily-data filter (positive day, relative volume and close near day high). It does not validate intraday 30-minute buying, sector strength or next-day performance. Use independent checks before trading.")
