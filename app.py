import datetime as dt

import altair as alt
import pandas as pd
import requests
import streamlit as st

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
AIRPORTS = {
    "IXB": "Bagdogra", "BLR": "Bengaluru", "DEL": "Delhi", "BOM": "Mumbai",
    "CCU": "Kolkata", "MAA": "Chennai", "HYD": "Hyderabad", "GAU": "Guwahati",
    "PNQ": "Pune", "COK": "Kochi", "AMD": "Ahmedabad", "GOI": "Goa",
}

st.set_page_config(page_title="Fare Watch", page_icon="✈️", layout="centered")

st.markdown("""<style>
.block-container {max-width: 760px; padding: 3.5rem 1rem 2rem;}
.pass {background:#12355B; color:#fff; border-radius:18px; overflow:hidden; margin:1rem 0;}
.route {display:flex; justify-content:space-between; align-items:center; padding:1.2rem 1.4rem;}
.code {font-size:clamp(2rem,10vw,3rem); font-weight:800; line-height:1;}
.city {opacity:.8; font-size:.9rem;}
.tear {border-top:2px dashed rgba(255,255,255,.35);}
.stats {display:grid; grid-template-columns:repeat(2,1fr); gap:1rem; padding:1.2rem 1.4rem;}
.stats b {display:block; font-size:1.5rem;}
.stats span {opacity:.75; font-size:.85rem;}
.verdict {padding:1rem 1.4rem; color:#14202B; font-weight:600;}
.book {background:#8FE3B0;} .wait {background:#FFD37A;} .unsure {background:#D7E3F0;}
@media (min-width:600px) {.stats {grid-template-columns:repeat(4,1fr);}}
</style>""", unsafe_allow_html=True)


def saved_key():
    try:
        return st.secrets.get("SERPAPI_KEY", "")
    except FileNotFoundError:
        return ""


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_fares(origin, dest, date, api_key):
    params = {
        "engine": "google_flights", "departure_id": origin, "arrival_id": dest,
        "outbound_date": date, "type": 2, "currency": "INR", "gl": "in",
        "hl": "en", "api_key": api_key,
    }
    try:
        data = requests.get("https://serpapi.com/search", params=params, timeout=60).json()
    except (requests.RequestException, ValueError):
        # The original error can contain the API key, so don't display it
        raise RuntimeError("Could not reach SerpApi. Check your internet and try again.")
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


def build_history(insights, current):
    by_day = {}
    for ts, price in insights.get("price_history", []):
        day = dt.datetime.fromtimestamp(ts, IST).date()
        by_day[day] = min(price, by_day.get(day, price))
    if current:
        by_day[dt.datetime.now(IST).date()] = current
    return pd.DataFrame(sorted(by_day.items()), columns=["date", "price"])


def suggest(prices, current, days_left, target):
    if target and current <= target:
        return "book", "Book now. The fare is at or below your target."
    if days_left <= 21:
        return "book", "Book now. You are within 3 weeks of travel."
    if len(prices) < 7:
        return "unsure", "Not enough history yet. Check again in a few days."
    if (prices < current).mean() <= 0.25:
        return "book", "Book now. This is among the cheapest 25% of fares seen."
    if len(prices) >= 10 and prices.iloc[-3:].mean() > prices.iloc[-10:-3].mean() * 1.05:
        return "book", "Book now. Fares are rising."
    return "wait", "Wait and check again tomorrow."


def fare_chart(df):
    data = df.assign(date=pd.to_datetime(df["date"]))
    base = alt.Chart(data).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelOverlap=True)),
        y=alt.Y("price:Q", title="Fare (₹)", scale=alt.Scale(zero=False, padding=20)),
        tooltip=[alt.Tooltip("date:T", format="%a, %d %b"),
                 alt.Tooltip("price:Q", title="Fare ₹", format=",")],
    )
    line = base.mark_line(color="#2F80ED", strokeWidth=3, interpolate="step-after")
    dots = base.mark_circle(color="#2F80ED", size=35)
    low = alt.Chart(data.loc[[data["price"].idxmin()]]).mark_point(
        color="#1E9E5A", size=180, filled=True).encode(x="date:T", y="price:Q")
    return (line + dots + low).properties(height=320)


st.title("✈️ Fare Watch")
st.write("See how your fare has moved and whether to book.")

today = dt.datetime.now(IST).date()
default_date = max(dt.date(2027, 2, 7), today)

with st.form("search"):
    c1, c2 = st.columns(2)
    label = lambda c: f"{AIRPORTS[c]} ({c})" if c in AIRPORTS else c
    origin = c1.selectbox("From", list(AIRPORTS), 0, format_func=label, accept_new_options=True)
    dest = c2.selectbox("To", list(AIRPORTS), 1, format_func=label, accept_new_options=True)
    travel = c1.date_input("Travel date", default_date, min_value=today,
                           max_value=today + dt.timedelta(days=330), format="DD/MM/YYYY")
    target = c2.number_input("Target fare in ₹ (optional)", min_value=0, step=500)
    api_key = saved_key() or st.text_input("SerpApi key", type="password")
    submitted = st.form_submit_button("Check fares", type="primary", width="stretch")

if not submitted:
    st.info("Choose your route and date, then tap Check fares.")
    st.stop()

origin, dest = (origin or "").strip().upper(), (dest or "").strip().upper()
if not all(len(c) == 3 and c.isalpha() for c in (origin, dest)) or origin == dest:
    st.error("Choose two different airports, using 3-letter codes.")
    st.stop()
if not api_key:
    st.error("Enter your SerpApi key.")
    st.stop()

try:
    with st.spinner("Checking fares..."):
        data = fetch_fares(origin, dest, travel.isoformat(), api_key)
except RuntimeError as e:
    st.error(str(e))
    st.stop()

flights = data.get("best_flights", []) + data.get("other_flights", [])
insights = data.get("price_insights", {})
listed = [f["price"] for f in flights if "price" in f]
current = insights.get("lowest_price") or (min(listed) if listed else None)
if not current:
    st.warning("No fares found. Try another date or route.")
    st.stop()

df = build_history(insights, current)
days_left = (travel - today).days
kind, message = suggest(df["price"], current, days_left, target)

st.markdown(
    f'<div class="pass"><div class="route">'
    f'<div><div class="code">{origin}</div><div class="city">{AIRPORTS.get(origin, "")}</div></div>'
    f'<div style="font-size:1.8rem">✈</div>'
    f'<div style="text-align:right"><div class="code">{dest}</div><div class="city">{AIRPORTS.get(dest, "")}</div></div>'
    f'</div><div class="tear"></div><div class="stats">'
    f'<div><span>Current fare</span><b>₹{current:,}</b></div>'
    f'<div><span>Lowest seen</span><b>₹{df["price"].min():,}</b></div>'
    f'<div><span>Highest seen</span><b>₹{df["price"].max():,}</b></div>'
    f'<div><span>Days to travel</span><b>{days_left}</b></div>'
    f'</div><div class="verdict {kind}">{message}</div></div>',
    unsafe_allow_html=True,
)

# 1. Google's verdict and usual range
st.subheader("Is this a good price?")
level = insights.get("price_level")
usual = insights.get("typical_price_range")
if level:
    st.write(f"Google rates this fare as **{level}**.")
if usual:
    low, high = usual
    start, end = min(low, current) * 0.9, max(high, current) * 1.1
    pos = lambda v: (v - start) / (end - start) * 100
    st.markdown(
        f'<div style="position:relative;height:14px;border-radius:7px;background:rgba(128,128,128,.25)">'
        f'<div style="position:absolute;left:{pos(low)}%;width:{pos(high) - pos(low)}%;'
        f'height:14px;background:#8FE3B0"></div>'
        f'<div style="position:absolute;left:{pos(current)}%;top:-4px;width:6px;height:22px;'
        f'margin-left:-3px;border-radius:3px;background:#2F80ED"></div></div>',
        unsafe_allow_html=True,
    )
    st.caption(f"Usual range (green): ₹{low:,} to ₹{high:,}. Blue marker: ₹{current:,}.")
else:
    st.caption("Google has no usual range for this search.")

# 2. Price change
older = df[df["date"] <= today - dt.timedelta(days=7)]
if not older.empty:
    diff = int(current - older["price"].iloc[-1])
    st.metric(
        "Change since a week ago",
        f"₹{current:,}",
        delta=f"{diff:+,}" if diff else "No change",
        delta_color="inverse" if diff else "off",
    )

# 3. Non-stop vs cheapest overall
priced = [f for f in flights if "price" in f and f.get("flights")]
if priced:
    st.subheader("Cheapest vs non-stop")
    cheapest = min(priced, key=lambda f: f["price"])
    direct = min((f for f in priced if len(f["flights"]) == 1),
                 key=lambda f: f["price"], default=None)

    def show(col, title, f):
        mins = f.get("total_duration", 0)
        stops = len(f["flights"]) - 1
        col.metric(title, f"₹{f['price']:,}")
        col.caption(f"{f['flights'][0].get('airline', '')}, {mins // 60}h {mins % 60}m, "
                    f"{'non-stop' if not stops else f'{stops} stop(s)'}")

    c1, c2 = st.columns(2)
    show(c1, "Cheapest overall", cheapest)
    if direct:
        show(c2, "Cheapest non-stop", direct)
        extra = direct["price"] - cheapest["price"]
        if extra:
            st.write(f"Flying non-stop costs **₹{extra:,} more**.")
        else:
            st.write("The cheapest flight is also non-stop.")
    else:
        c2.info("No non-stop flights found.")
        
st.subheader("Lowest fare over time")
if len(df) > 1:
    st.altair_chart(fare_chart(df), width="stretch")
else:
    st.info("Google has no price history for this route and date yet.")

if flights:
    st.subheader("Cheapest flights right now")
    rows = []
    for f in sorted(flights, key=lambda f: f.get("price", float("inf")))[:5]:
        legs = f.get("flights", [])
        if not legs or "price" not in f:
            continue
        mins = f.get("total_duration", 0)
        rows.append({
            "Fare (₹)": f["price"],
            "Airline": legs[0].get("airline", ""),
            "Departs": legs[0]["departure_airport"].get("time", "")[-5:],
            "Duration": f"{mins // 60}h {mins % 60}m",
            "Stops": len(legs) - 1,
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

st.caption("Suggestions come from simple rules on past fares, not a prediction. "
           "Confirm the final price before paying.")