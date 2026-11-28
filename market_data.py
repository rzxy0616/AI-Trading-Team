import requests
from datetime import datetime, timezone

BASE_URL = "https://api.binance.com"

SYMBOLS = ["BTCUSDT", "ETHUSDT", "ZECUSDT"]


def get_market_data(symbol):
    url = f"{BASE_URL}/api/v3/ticker/24hr"
    response = requests.get(
        url,
        params={"symbol": symbol},
        timeout=15
    )
    response.raise_for_status()

    data = response.json()

    return {
        "symbol": symbol,
        "price": float(data["lastPrice"]),
        "change_24h": float(data["priceChangePercent"]),
        "high_24h": float(data["highPrice"]),
        "low_24h": float(data["lowPrice"]),
        "volume": float(data["volume"]),
        "time": datetime.now(timezone.utc).isoformat()
    }


def get_all_market_data():
    results = []

    for symbol in SYMBOLS:
        try:
            results.append(get_market_data(symbol))
        except Exception as error:
            results.append({
                "symbol": symbol,
                "error": str(error)
            })

    return results


if __name__ == "__main__":
    for item in get_all_market_data():
        print(item)
