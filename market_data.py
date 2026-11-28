import requests
from datetime import datetime, timezone

BASE_URL = "https://api.kraken.com/0/public"

# 内部统一使用 USD 报价，避免将 USD 误认为 USDT
PAIRS = {
    "BTCUSD": "XBTUSD",
    "ETHUSD": "ETHUSD",
    "ZECUSD": "ZECUSD",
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

    if price <= 0 or opening <= 0:
        raise ValueError("Invalid market price")

    change = (price - opening) / opening * 100

    return {
        "symbol": symbol,
        "exchange_pair": pair,
        "base_currency": symbol.replace("USD", ""),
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
                "quote_currency": "USD",
                "source": "Kraken",
                "error": str(error)
            })

    return results


if __name__ == "__main__":
    for item in get_all_market_data():
        print(item)
