import os
import tempfile
import unittest

import paper_trader


class PaperTraderTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_db = paper_trader.DB_PATH

        paper_trader.DB_PATH = os.path.join(
            self.temp_dir.name,
            "test_paper_trading.db"
        )

        paper_trader.initialize()

    def tearDown(self):
        paper_trader.DB_PATH = self.original_db
        self.temp_dir.cleanup()

    def test_initial_account(self):
        account = paper_trader.get_account_summary()

        self.assertEqual(account["mode"], "PAPER_ONLY")
        self.assertEqual(account["currency"], "USD")
        self.assertEqual(account["available_balance"], 100.0)
        self.assertEqual(account["open_positions"], 0)

    def test_open_position(self):
        result = paper_trader.open_position(
            symbol="BTCUSD",
            side="LONG",
            entry=100,
            stop_loss=98,
            take_profit=103,
            quantity=0.1,
            leverage=2
        )

        self.assertEqual(result["status"], "OPENED")

        account = paper_trader.get_account_summary()

        self.assertEqual(account["open_positions"], 1)
        self.assertLess(account["available_balance"], 100)

    def test_stop_loss(self):
        paper_trader.open_position(
            symbol="BTCUSD",
            side="LONG",
            entry=100,
            stop_loss=98,
            take_profit=103,
            quantity=0.1,
            leverage=2
        )

        result = paper_trader.monitor_positions({
            "BTCUSD": 97
        })

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["reason"], "STOP_LOSS")

        account = paper_trader.get_account_summary()

        self.assertEqual(account["open_positions"], 0)
        self.assertEqual(account["total_trades"], 1)

    def test_take_profit(self):
        paper_trader.open_position(
            symbol="ETHUSD",
            side="LONG",
            entry=100,
            stop_loss=98,
            take_profit=103,
            quantity=0.1,
            leverage=2
        )

        result = paper_trader.monitor_positions({
            "ETHUSD": 104
        })

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["reason"], "TAKE_PROFIT")

        account = paper_trader.get_account_summary()

        self.assertEqual(account["open_positions"], 0)
        self.assertEqual(account["total_trades"], 1)
        self.assertEqual(account["winning_trades"], 1)

    def test_leverage_limit(self):
        with self.assertRaises(ValueError):
            paper_trader.open_position(
                symbol="BTCUSD",
                side="LONG",
                entry=100,
                stop_loss=98,
                take_profit=103,
                quantity=0.1,
                leverage=10
            )

    def test_invalid_price(self):
        with self.assertRaises(ValueError):
            paper_trader.open_position(
                symbol="BTCUSD",
                side="LONG",
                entry=float("nan"),
                stop_loss=98,
                take_profit=103,
                quantity=0.1,
                leverage=2
            )

    def test_no_negative_available_balance(self):
        paper_trader.open_position(
            symbol="BTCUSD",
            side="LONG",
            entry=100,
            stop_loss=98,
            take_profit=103,
            quantity=0.1,
            leverage=2
        )

        paper_trader.close_position(
            "BTCUSD",
            1,
            "TEST_LARGE_LOSS"
        )

        account = paper_trader.get_account_summary()

        self.assertGreaterEqual(
            account["available_balance"],
            0
        )


if __name__ == "__main__":
    unittest.main()
