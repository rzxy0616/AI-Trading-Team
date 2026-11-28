import requests
from datetime import datetime, timezone

BASE_URL = "https://api.kraken.com/0/public"

PAIRS = {
    "BTCUSDT": "XBTUSD",
    "ETHUSDT": "ETHUSD",
    "ZECUSDT": "ZECUSD",
}


def request_kraken(endpoint, params):
    response = requests.get(
        f"{BASE_URL}/{endpoint}",
        params=params,
        timeout=20,
        headers={"User-Agent": "AI-Trading-Team/1.0"}
    )

    response.raise_for_status()
    data = response.json()

    if data.get("error"):
        raise RuntimeError(str(data["error"]))

    return data["result"]


def get_market_data(symbol):
    if symbol not in PAIRS:
        raise ValueError(f"Unsupported symbol: {symbol}")

    pair = PAIRS[symbol]

    result = request_kraken(
        "Ticker",
        {"pair": pair}
    )

    ticker = next(iter(result.values()))

    price = float(ticker["c"][0])
    opening = float(ticker["o"])

    change = (
        (price - opening) / opening * 100
        if opening else 0
    )

    return {
        "symbol": symbol,
        "exchange_pair": pair,
        "quote_currency": "USD",
        "price": price,
        "change_24h": change,
        "high_24h": float(ticker["h"][1]),
        "low_24h": float(ticker["l"][1]),
        "volume": float(ticker["v"][1]),
        "source": "Kraken",
        "time": datetime.now(timezone.utc).isoformat()
    }


def get_all_market_data():
    results = []

    for symbol in PAIRS:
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
