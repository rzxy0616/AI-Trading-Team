import requests
from datetime import datetime, timezone

API_HOSTS = [
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api4.binance.com",
]

SYMBOLS = ["BTCUSDT", "ETHUSDT", "ZECUSDT"]


def get_market_data(symbol):
    errors = []

    for host in API_HOSTS:
        url = f"{host}/api/v3/ticker/24hr"

        try:
            response = requests.get(
                url,
                params={"symbol": symbol},
                headers={"User-Agent": "AI-Trading-Team/1.0"},
                timeout=15
            )

            response.raise_for_status()
            data = response.json()

            if "lastPrice" not in data:
                raise ValueError(f"Unexpected API response: {data}")

            return {
                "symbol": symbol,
                "price": float(data["lastPrice"]),
                "change_24h": float(data["priceChangePercent"]),
                "high_24h": float(data["highPrice"]),
                "low_24h": float(data["lowPrice"]),
                "volume": float(data["volume"]),
                "source": host,
                "time": datetime.now(timezone.utc).isoformat()
            }

        except Exception as error:
            errors.append(f"{host}: {type(error).__name__}: {error}")

    raise RuntimeError(
        f"All Binance endpoints failed for {symbol}: "
        + " | ".join(errors)
    )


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
