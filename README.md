# NSE Stock Screener

A clean, NSE-focused equity market screener with price/volume momentum filters and a BTST watchlist.

## Features
- NSE-listed equity universe (cash-market securities only).
- Daily price and traded-volume change.
- Weekly, monthly and quarterly momentum views.
- Strong-move / volume-spike scanner.
- BTST watchlist with configurable price band (default ₹100–₹2,000).
- White dashboard with the top 15 matches highlighted in green.
- Filters for symbol, price, minimum change and volume.

## Data and limitations
This first version is based on NSE daily cash-market bhavcopy data. It is **not an exchange-certified trading terminal** and does not provide guaranteed live quotes, 30-minute candles, order-flow/big-buyer detection or verified sector breadth. Daily-data BTST results are research candidates, not trade recommendations. NSE data availability and package/API changes can affect refreshes.

## Run locally
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy
Push this repository to GitHub and deploy it on Streamlit Community Cloud with:
- Main file: `app.py`
- Python dependencies: `requirements.txt`

## Disclaimer
For educational and research use only. Not investment advice. Verify all prices and corporate actions independently before making decisions.
