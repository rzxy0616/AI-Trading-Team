import pytest

from ai_trading_team.agents.base import AgentError
from ai_trading_team.agents.lab import StrategyLab
from ai_trading_team.agents.reporter import Reporter
from ai_trading_team.journal import Journal

from conftest import make_bars


def test_backtest_reports_out_of_sample_split():
    lab = StrategyLab()
    bars = make_bars(n=200, start=100.0, step=0.3)
    result = lab.backtest_breakout(bars)
    assert result.train_trades + result.test_trades > 0
    assert 0.0 <= result.win_rate <= 1.0
    assert result.net_pnl_usd != 0 or result.train_trades == 0
    report = lab.report(result)
    assert report.agent == "lab"
    assert "OOS" in report.summary


def test_report_refuses_zero_out_of_sample_trades():
    lab = StrategyLab()

    class Zero:
        strategy = "breakout"
        train_trades = 5
        test_trades = 0
        net_pnl_usd = 12.0
        win_rate = 0.6
        expectancy_usd = 2.4
        max_drawdown_usd = 10.0

        def to_row(self):
            return {}

    with pytest.raises(AgentError, match="out-of-sample"):
        lab.report(Zero())  # type: ignore[arg-type]


def test_not_enough_bars_raises():
    lab = StrategyLab()
    with pytest.raises(AgentError, match="not enough bars"):
        lab.backtest_breakout(make_bars(n=10))


def test_reporter_chains_reports_into_journal(tmp_path):
    journal = Journal(path=tmp_path / "j.jsonl")
    reporter = Reporter(journal)
    lab = StrategyLab()
    report = lab.report(lab.backtest_breakout(make_bars(n=200)))
    reporter.record_report(report)
    reporter.record_approval("sig-1", approved=False, note="too risky")
    assert journal.verify()
    assert [e["kind"] for e in journal.entries()] == ["report:lab", "user_approval"]
