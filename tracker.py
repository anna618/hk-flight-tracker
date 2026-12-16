import json
import os
import random
import re
import time
from datetime import date, datetime, timedelta, timezone
from fast_flights import FlightQuery, Passengers, create_query, get_flights

ORIGIN = "TPE"
DESTINATION = "HKG"
START_DATE = date(2027, 6, 1)
END_DATE = date(2027, 6, 30)
NIGHTS_OPTIONS = [7, 8]  # 7晚=8天7夜, 8晚=9天8夜

# 廉價航空補正：避免 Google Flights 回傳未含 20KG 託運的裸票價
LCC_KEYWORDS = ["香港快運", "HK Express", "大灣區", "Greater Bay", "UO", "HB"]
LCC_BAGGAGE_BUFFER_TWD = 2000
DATA_FILE = "data.json"


def parse_price(price_raw) -> int | None:
    if price_raw is None:
        return None
    digits = re.sub(r"[^\d]", "", str(price_raw))
    return int(digits) if digits else None


def is_lcc(airline_name: str) -> bool:
    return any(k.upper() in airline_name.upper() for k in LCC_KEYWORDS)


def search_round_trip(dep_date: str, ret_date: str) -> dict | None:
    query = create_query(
        flights=[
            FlightQuery(date=dep_date, from_airport=ORIGIN, to_airport=DESTINATION, max_stops=0),
            FlightQuery(date=ret_date, from_airport=DESTINATION, to_airport=ORIGIN, max_stops=0),
        ],
        seat="economy",
        trip="round-trip",
        passengers=Passengers(adults=1),
        currency="TWD",
        language="zh-TW",
        checked_bags=1,
        exclude_basic_economy=True,
    )
    try:
        res = get_flights(query)
    except Exception as e:
        print(f"查詢 {dep_date}~{ret_date} 失敗: {e}")
        return None

    flights = getattr(res, "flights", res if isinstance(res, list) else [])
    best = None

    for f in flights:
        raw_price = parse_price(getattr(f, "price", None))
        if not raw_price:
            continue

        airline = getattr(f, "airline", None) or getattr(f, "airlines", None) or getattr(f, "name", "未知航空")
        if isinstance(airline, list):
            airline = ", ".join(airline)

        est_price = raw_price
        bag_note = "傳統/含託運篩選"
        if is_lcc(str(airline)) and raw_price < 6500:
            est_price = raw_price + LCC_BAGGAGE_BUFFER_TWD
            bag_note = f"廉航+預估20KG(+NT${LCC_BAGGAGE_BUFFER_TWD})"

        if best is None or est_price < best["estimated_price"]:
            best = {
                "dep_date": dep_date,
                "ret_date": ret_date,
                "airline": str(airline),
                "raw_price": raw_price,
                "estimated_price": est_price,
                "baggage_note": bag_note,
                "url": (
                    f"https://www.google.com/travel/flights?q=Flights%20to%20{DESTINATION}"
                    f"%20from%20{ORIGIN}%20on%20{dep_date}%20through%20{ret_date}&curr=TWD&hl=zh-TW"
                ),
            }
    return best


def main():
    history = {}
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            old_data = json.load(f)
            history = old_data.get("history", {})

    offers = []
    current = START_DATE
    while current <= END_DATE:
        for nights in NIGHTS_OPTIONS:
            dep_str = current.isoformat()
            ret_str = (current + timedelta(days=nights)).isoformat()
            key = f"{dep_str}_{ret_str}"

            print(f"掃描 {dep_str} ~ {ret_str} ...")
            offer = search_round_trip(dep_str, ret_str)

            if offer:
                prev_min = history.get(key, {}).get("min_price")
                offer["days"] = nights + 1
                offer["min_price"] = min(prev_min, offer["estimated_price"]) if prev_min else offer["estimated_price"]
                history[key] = {"min_price": offer["min_price"], "last_offer": offer}
                offers.append(offer)
            elif key in history and "last_offer" in history[key]:
                cached = dict(history[key]["last_offer"])
                if "(快取)" not in cached.get("baggage_note", ""):
                    cached["baggage_note"] = cached.get("baggage_note", "") + " (上次快取)"
                offers.append(cached)

            time.sleep(random.uniform(2.0, 4.0))
        current += timedelta(days=1)

    offers.sort(key=lambda x: x["estimated_price"])
    tw_time = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M (台灣時間)")

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump({"updated_at": tw_time, "offers": offers, "history": history}, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
