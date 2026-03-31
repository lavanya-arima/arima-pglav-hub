import streamlit as st
import pandas as pd
import requests
import time
import plotly.graph_objects as go
import yfinance as yf

st.set_page_config(page_title="ARIMA Signal Terminal", layout="wide")
FIREBASE_BASE = "https://arima-trading-default-rtdb.asia-southeast1.firebasedatabase.app"

with st.sidebar:
    st.title("⚙️ Control Panel")
    d_id = st.text_input("Dhan Client ID", placeholder="Enter Dhan ID")
    d_token = st.text_input("Dhan API Token", type="password", placeholder="Enter Token")
    
    inst = st.selectbox("Asset / Instrument:", ["NIFTY 50", "BANK NIFTY", "SENSEX"])
    db_key = inst.replace(" ", "_")
    
    trade_mode = st.radio("Execution Mode:", ["📝 Paper Trade", "🟢 Live Trade"])
    t_style = st.radio("Strategy Mode:", ["🚀 Option Buying", "🛡️ Option Selling"])
    
    st.subheader("🛡️ Risk Manager")
    sl_type = st.selectbox("Exit Rule:", ["Fixed SL Points", "Trailing SL (TSL)", "Premium Based %", "Hold Till Opposite Signal 🔄"])
    sl_val = st.number_input("SL Value:", value=20)
    
    if st.button("💾 SAVE & ACTIVATE", type="primary", use_container_width=True):
        if trade_mode == "🟢 Live Trade" and (not d_id or not d_token):
            st.error("Live Trade requires Dhan ID & Token!")
        else:
            cfg_payload = {"dhan_id": d_id, "dhan_token": d_token, "instrument": inst, "trade_mode": trade_mode, "trade_style": t_style, "sl_type": sl_type, "sl_val": sl_val}
            requests.put(f"{FIREBASE_BASE}/settings.json", json=cfg_payload)
            st.success(f"Tracking {inst} seamlessly!")

def get_live_data(key):
    try:
        res = requests.get(f"{FIREBASE_BASE}/live/{key}.json", timeout=3)
        if res.status_code == 200 and res.json(): return res.json()
    except: pass
    return None

@st.cache_data(ttl=60)
def get_intraday_data(symbol):
    try:
        yf_sym = "^NSEBANK" if symbol == "BANK NIFTY" else "^BSESN" if symbol == "SENSEX" else "^NSEI"
        df = yf.Ticker(yf_sym).history(period="1d", interval="5m")
        return df if not df.empty else None
    except: return None

live = get_live_data(db_key)
if not live:
    st.warning(f"⏳ Connecting to Cloud for {inst}... Please ensure algo.py is running.")
    time.sleep(2); st.rerun()

snap = live.get("snap", {})
charts = live.get("chart", {})

st.title(f"🖥️ {inst} Hub | 🕒 Updated: {live.get('updated_at', 'Live')}")

t1, t2, t3, t4 = st.tabs(["🏠 MAIN HUB", "📊 FULL GREEKS CHAIN", "🚀 BUYER'S ZONE", "🛡️ SELLER'S ZONE"])

with t1:
    r1, r2, r3, r4 = st.columns(4)
    r1.metric("REAL LTP", f"₹ {snap.get('ltp', 0)}")
    r2.metric("SIGNAL", snap.get('signal', 'NEUTRAL'))
    r3.metric("STRATEGY", snap.get('strategy', 'Waiting'))
    r4.metric("LIVE P&L", "₹ 0.0")

    st.subheader("📋 Active Execution Legs")
    legs = snap.get("legs", [])
    if legs: st.table(pd.DataFrame(legs))
    else: st.write("No active legs.")

    st.markdown("---")
    
    c_chart, c_table = st.columns([1.8, 1])
    
    with c_chart:
        st.subheader("📈 Live Price vs HV Fib Levels")
        df_candles = get_intraday_data(inst)
        if df_candles is not None:
            fig = go.Figure(data=[go.Candlestick(x=df_candles.index, open=df_candles['Open'], high=df_candles['High'], low=df_candles['Low'], close=df_candles['Close'], name="Price")])
            
            for name, price in snap.get("dynamic_levels", {}).items():
                if "FFP" in name: color = "#ffffff"
                elif name in ["TS", "TC"]: color = "#16ec1d"
                elif name in ["STS", "STC"]: color = "#e80d0d"
                elif name in ["DZH", "DZL", "SDZH", "SDZL"]: color = "#ef8c0b"
                elif name in ["TZL", "TZH", "STZL", "STZH"]: color = "#ec077d"
                elif name in ["GR", "SGR"]: color = "#e4bd0d"
                else: color = "#888888" 
                fig.add_hline(y=price, line_width=2, line_color=color, annotation_text=f"{name}", annotation_position="right", annotation_font_color=color)
                
            fig.update_layout(height=450, template="plotly_dark", xaxis_rangeslider_visible=False, margin=dict(l=0, r=40, t=20, b=0))
            st.plotly_chart(fig, use_container_width=True)

    with c_table:
        st.subheader("⚖️ Force & Greeks Summary")
        
        # 💥 మీ అసలైన RISE & DECAY Force టేబుల్
        force_df = pd.DataFrame({
            "Market Force": ["🚀 Rise Force", "🧊 Decay Force"], 
            "Call (CE)": [f"{snap.get('call_rise', 0)} pts", f"{snap.get('call_decay', 0)} pts"], 
            "Put (PE)": [f"{snap.get('put_rise', 0)} pts", f"{snap.get('put_decay', 0)} pts"]
        })
        st.table(force_df)

        ce = snap.get('chg_ce', {}); pe = snap.get('chg_pe', {})
        def fmt(v, is_gamma=False):
            if v == 0: return "➖ 0.00"
            decimals = 4 if is_gamma else 2
            val = float(v)
            formatted = f"{abs(val):.{decimals}f}"
            return f"🔼 {formatted}" if val > 0 else f"🔽 {formatted}"

        g_df = pd.DataFrame({
            "Metric": ["Gamma (Γ)", "Vega (V)", "Theta (Θ)", "Omega (Ω)"],
            "Call (CE)": [fmt(ce.get('gamma',0), True), fmt(ce.get('vega',0)), fmt(ce.get('theta',0)), fmt(ce.get('omega',0))],
            "Put (PE)": [fmt(pe.get('gamma',0), True), fmt(pe.get('vega',0)), fmt(pe.get('theta',0)), fmt(pe.get('omega',0))]
        })
        st.table(g_df)

with t2:
    st.subheader(f"📊 {inst} Full Option Chain")
    chain = snap.get("full_chain", [])
    if chain: st.dataframe(pd.DataFrame(chain), use_container_width=True, height=400)

with t3:
    st.header("🚀 Buying Zone (Momentum & Leverage)")
    c1, c2 = st.columns(2)
    if charts.get("time") and len(charts["time"]) > 1:
        with c1:
            st.write("🌊 **Vega Momentum Plot**")
            st.line_chart(pd.DataFrame({"CE Vega": charts["vega_ce"], "PE Vega": charts["vega_pe"]}, index=charts["time"]))
        with c2:
            st.write("⚡ **Omega Change Plot**")
            st.line_chart(pd.DataFrame({"CE Omega": charts["omega_ce"], "PE Omega": charts["omega_pe"]}, index=charts["time"]))

with t4:
    st.header("🛡️ Selling Zone (Decay & Volatility)")
    if charts.get("time") and len(charts["time"]) > 1:
        st.write("⏳ **Theta Decay Plot**")
        st.line_chart(pd.DataFrame({"CE Theta": charts["theta_ce"], "PE Theta": charts["theta_pe"]}, index=charts["time"]))

time.sleep(2); st.rerun()