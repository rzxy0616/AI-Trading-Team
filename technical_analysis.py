import requests


def get_klines(symbol, interval="15m", limit=100):
    url = "https://api.binance.com/api/v3/klines"

    response = requests.get(
        url,
        params={
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        },
        timeout=15
    )

    response.raise_for_status()

    data = response.json()

    return [float(item[4]) for item in data]


def calculate_rsi(prices, period=14):
    if len(prices) <= period:
        return None

    gains = []
    losses = []

    for i in range(1, len(prices)):
        change = prices[i] - prices[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    for i in range(period, len(gains)):
        avg_gain = (
            avg_gain * (period - 1) + gains[i]
        ) / period

        avg_loss = (
            avg_loss * (period - 1) + losses[i]
        ) / period

    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss

    return 100 - (100 / (1 + rs))


def calculate_ema(prices, period):
    multiplier = 2 / (period + 1)

    ema = sum(prices[:period]) / period

    for price in prices[period:]:
        ema = (price - ema) * multiplier + ema

    return ema


def analyze(symbol):
    prices = get_klines(symbol)

    rsi = calculate_rsi(prices)

    ema12 = calculate_ema(prices, 12)
    ema26 = calculate_ema(prices, 26)

    macd = ema12 - ema26

    if rsi is None:
        raise ValueError("Insufficient price data")

    if rsi < 30 and macd > 0:
        signal = "WATCH_LONG"

    elif rsi > 70 and macd < 0:
        signal = "WATCH_SHORT"

    else:
        signal = "NEUTRAL"

    return {
        "symbol": symbol,
        "price": prices[-1],
        "rsi": round(rsi, 2),
        "macd": round(macd, 6),
        "signal": signal
    }


if __name__ == "__main__":
    for symbol in ["BTCUSDT", "ETHUSDT", "ZECUSDT"]:
        try:
            print(analyze(symbol))
        except Exception as error:
            print(symbol, "ERROR:", error)
