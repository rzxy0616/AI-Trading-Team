import math
import requests
BASE_URL = "https://api.kraken.com/0/public"
PAIRS = {
    "BTCUSD": "XBTUSD",
    "ETHUSD": "ETHUSD",
    "ZECUSD": "ZECUSD",
}
INTERVALS = {
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
}
TIMEFRAME = "15m"
CANDLE_LIMIT = 100
MIN_CANDLES = 60
def get_ohlcv(symbol, interval=TIMEFRAME, limit=CANDLE_LIMIT):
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
        timeout=20,
        headers={"User-Agent": "AI-Trading-Team/1.0"}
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
    # 排除最后一根尚未确认收盘的 K 线
    candles = candles[:-1]
    parsed = []
    for candle in candles[-limit:]:
        item = {
            "time": int(candle[0]),
            "open": float(candle[1]),
            "high": float(candle[2]),
            "low": float(candle[3]),
            "close": float(candle[4]),
            "vwap": float(candle[5]),
            "volume": float(candle[6]),
            "count": int(candle[7])
        }
        values = [
            item["open"],
            item["high"],
            item["low"],
            item["close"],
            item["volume"]
        ]
        if not all(math.isfinite(x) for x in values):
            continue
        if min(values[:4]) <= 0 or item["volume"] < 0:
            continue
        if item["high"] < item["low"]:
            continue
        parsed.append(item)
    if len(parsed) < MIN_CANDLES:
        raise ValueError("Insufficient valid closed candles")
    return parsed
# 兼容旧接口：仍然返回收盘价数组
def get_klines(symbol, interval=TIMEFRAME, limit=CANDLE_LIMIT):
    candles = get_ohlcv(symbol, interval, limit)
    return [candle["close"] for candle in candles]
def calculate_ema(prices, period):
    if len(prices) < period:
        raise ValueError("Insufficient data for EMA")
    multiplier = 2 / (period + 1)
    ema = sum(prices[:period]) / period
    for price in prices[period:]:
        ema = (
            (price - ema) * multiplier + ema
        )
    return ema
def calculate_ema_series(prices, period):
    if len(prices) < period:
        raise ValueError("Insufficient data for EMA series")
    multiplier = 2 / (period + 1)
    ema = sum(prices[:period]) / period
    output = [None] * (period - 1)
    output.append(ema)
    for price in prices[period:]:
        ema = (
            (price - ema) * multiplier + ema
        )
        output.append(ema)
    return output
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
        return 100.0 if avg_gain > 0 else 50.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))
def calculate_macd(prices):
    ema12 = calculate_ema_series(prices, 12)
    ema26 = calculate_ema_series(prices, 26)
    macd_values = []
    for fast, slow in zip(ema12, ema26):
        if fast is None or slow is None:
            continue
        macd_values.append(fast - slow)
    signal_values = calculate_ema_series(
        macd_values,
        9
    )
    macd = macd_values[-1]
    signal_line = signal_values[-1]
    histogram = macd - signal_line
    return macd, signal_line, histogram
def calculate_volume_ratio(candles, period=20):
    if len(candles) <= period:
        return None
    current_volume = candles[-1]["volume"]
    previous_volumes = [
        candle["volume"]
        for candle in candles[-period-1:-1]
    ]
    average_volume = (
        sum(previous_volumes) / len(previous_volumes)
    )
    if average_volume <= 0:
        return None
    return current_volume / average_volume
def analyze(symbol):
    candles = get_ohlcv(symbol)
    prices = [
        candle["close"]
        for candle in candles
    ]
    current_price = prices[-1]
    previous_price = prices[-2]
    # RSI
    rsi = calculate_rsi(prices, 14)
    if rsi is None:
        raise ValueError("RSI calculation failed")
    # EMA 趋势
    ema20 = calculate_ema(prices, 20)
    ema50 = calculate_ema(prices, 50)
    # MACD
    macd, macd_signal, macd_histogram = (
        calculate_macd(prices)
    )
    # 成交量确认
    volume_ratio = calculate_volume_ratio(
        candles,
        20
    )
    if volume_ratio is None:
        raise ValueError("Volume calculation failed")
    # 多头条件
    long_conditions = {
        "trend": current_price > ema20 > ema50,
        "macd": macd_histogram > 0,
        "rsi": 50 <= rsi <= 68,
        "volume": volume_ratio >= 1.0,
        "momentum": current_price > previous_price
    }
    # 空头条件
    short_conditions = {
        "trend": current_price < ema20 < ema50,
        "macd": macd_histogram < 0,
        "rsi": 32 <= rsi <= 50,
        "volume": volume_ratio >= 1.0,
        "momentum": current_price < previous_price
    }
    long_score = sum(long_conditions.values())
    short_score = sum(short_conditions.values())
    # 必须满足趋势、MACD、成交量三个核心条件
    long_core = (
        long_conditions["trend"]
        and long_conditions["macd"]
        and long_conditions["volume"]
    )
    short_core = (
        short_conditions["trend"]
        and short_conditions["macd"]
        and short_conditions["volume"]
    )
    # 综合评分至少 4/5，避免单一指标触发
    if long_core and long_score >= 4 and long_score > short_score:
        signal = "WATCH_LONG"
    elif short_core and short_score >= 4 and short_score > long_score:
        signal = "WATCH_SHORT"
    else:
        signal = "NEUTRAL"
    return {
        "symbol": symbol,
        "price": current_price,
        "rsi": round(rsi, 2),
        "macd": round(macd, 6),
        "macd_signal": round(macd_signal, 6),
        "macd_histogram": round(macd_histogram, 6),
        "ema20": round(ema20, 6),
        "ema50": round(ema50, 6),
        "volume_ratio": round(volume_ratio, 4),
        "long_score": long_score,
        "short_score": short_score,
        "long_conditions": long_conditions,
        "short_conditions": short_conditions,
        "signal": signal,
        "timeframe": TIMEFRAME,
        "source": "Kraken"
    }
if __name__ == "__main__":
    for symbol in PAIRS:
        try:
            print(analyze(symbol))
        except Exception as error:
            print(symbol, "ERROR:", error)
