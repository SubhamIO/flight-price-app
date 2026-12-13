# pip install requests
import requests, datetime as dt

r = requests.get("https://serpapi.com/search", params={
    "engine": "google_flights",
    "departure_id": "IXB",
    "arrival_id": "BLR",
    "outbound_date": "2027-02-07",
    "type": 2,            # one-way
    "currency": "INR",
    "gl": "in",
    "api_key": "6390b55635289205bf995865ed740ddaabf992eb2ada54ff621eb0d71572dd43",
}, timeout=60).json()

if "error" in r:
    print(r["error"])

history = r.get("price_insights", {}).get("price_history", [])
print(len(history), "days of history")
for ts, price in history:
    d = dt.datetime.fromtimestamp(ts)
    print(d.strftime("%d %b %a"), price)