class RiskManager:
    def __init__(
        self,
        risk_per_trade=0.01,
        max_leverage=3,
        max_margin_ratio=0.30
    ):
        self.risk_per_trade = risk_per_trade
        self.max_leverage = max_leverage
        self.max_margin_ratio = max_margin_ratio
    def evaluate(
        self,
        symbol,
        side,
        balance,
        entry,
        stop_loss,
        take_profit,
        leverage
    ):
        errors = []
        if side not in ("LONG", "SHORT"):
            errors.append("Invalid trading direction")
        if min(balance, entry, stop_loss, take_profit) <= 0:
            errors.append("Prices and balance must be positive")
        if leverage < 1 or leverage > self.max_leverage:
            errors.append("Leverage exceeds safety limit")
        if errors:
            return {
                "symbol": symbol,
                "approved": False,
                "errors": errors
            }
        if side == "LONG":
            valid = stop_loss < entry < take_profit
        else:
            valid = take_profit < entry < stop_loss
        if not valid:
            return {
                "symbol": symbol,
                "approved": False,
                "errors": ["Invalid entry/SL/TP structure"]
            }
        risk_amount = balance * self.risk_per_trade
        stop_distance = abs(entry - stop_loss)
        quantity = risk_amount / stop_distance
        notional = quantity * entry
        margin_required = notional / leverage
        # 保留30%的保证金上限，仅容忍浮点计算误差
        margin_limit = balance * self.max_margin_ratio
        if margin_required > margin_limit + 1e-9:
            return {
                "symbol": symbol,
                "approved": False,
                "errors": ["Required margin exceeds safety limit"]
            }
        reward_distance = abs(take_profit - entry)
        risk_reward = reward_distance / stop_distance
        # 保留1.5的最低盈亏比，仅容忍浮点计算误差
        if risk_reward < 1.5 - 1e-9:
            return {
                "symbol": symbol,
                "approved": False,
                "errors": ["Risk/reward ratio below 1.5"]
            }
        return {
            "symbol": symbol,
            "side": side,
            "approved": True,
            "risk_amount": round(risk_amount, 2),
            "quantity": round(quantity, 6),
            "notional": round(notional, 2),
            "margin_required": round(margin_required, 2),
            "leverage": leverage,
            "risk_reward": round(risk_reward, 2),
            "stop_loss": stop_loss,
            "take_profit": take_profit
        }
if __name__ == "__main__":
    manager = RiskManager()
    result = manager.evaluate(
        symbol="BTCUSD",
        side="LONG",
        balance=100,
        entry=90000,
        stop_loss=89000,
        take_profit=92000,
        leverage=2
    )
    print("=== RISK MANAGEMENT REPORT ===")
    print(result)
