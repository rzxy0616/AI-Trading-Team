
import requests

BASE_URL = "https://api.kraken.com/0/public"

PAIRS = {
    "BTCUSDT": "XBTUSD",
    "ETHUSDT": "ETHUSD",
    "ZECUSDT": "ZECUSD",
}

INTERVALS = {
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
}


def get_klines(symbol, interval="15m", limit=100):
    if symbol not in PAIRS:
        raise ValueError(f"Unsupported symbol: {symbol}")

    if interval not in INTERVALS:
        raise ValueError(f"Unsupported interval: {interval}")

    response = requests.get(
        f"{BASE_URL}/OHLC",
        params={
            "pair": PAIRS[symbol],
            "interval": INTERVALS[interval]
        },
        timeout=20
    )

    response.raise_for_status()
    data = response.json()

    if data.get("error"):
        raise RuntimeError(str(data["error"]))

    result = data["result"]

    candles = next(
        value for key, value in result.items()
        if key != "last"
    )

    # 最后一根 K 线可能尚未收盘，剔除
    candles = candles[:-1]

    prices = [
        float(candle[4])
        for candle in candles[-limit:]
    ]

    if len(prices) < 27:
        raise ValueError("Insufficient closed candles")

    return prices


def calculate_rsi(prices, period=14):
    if len(prices) <= period:
        return None

    changes = [
        prices[i] - prices[i - 1]
        for i in range(1, len(prices))
    ]

    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]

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
        ema = (
            (price - ema) * multiplier + ema
        )

    return ema


def analyze(symbol):
    prices = get_klines(symbol)

    rsi = calculate_rsi(prices)

    ema12 = calculate_ema(prices, 12)
    ema26 = calculate_ema(prices, 26)

    macd = ema12 - ema26

    if rsi is None:
        raise ValueError("RSI calculation failed")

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
        "signal": signal,
        "timeframe": "15m",
        "source": "Kraken"
    }


if __name__ == "__main__":
    for symbol in PAIRS:
        try:
            print(analyze(symbol))
        except Exception as error:
            print(symbol, "ERROR:", error)
