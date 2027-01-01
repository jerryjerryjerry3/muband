from datetime import datetime, time, timedelta, timezone
from getpass import getpass

import numpy as np
from alpaca.common.exceptions import APIError
from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from requests.exceptions import RequestException

from ou import fit_ou, z_score
from screener import start_screener, ticker_chosen, update_page, wait_for_ticker
from signals import get_signal, is_usable

FIT_SIZE = 240      # prices used for the fit
MU_LOOKBACK = 30    # minutes back when checking if the mean moved
MAX_AGE = timedelta(minutes=5)   # older prices don't count as live
SIP_DELAY = timedelta(minutes=16)   # all-exchange prices are free after 15 minutes


def ask_keys():
    # getpass hides what you type; the keys only ever live in memory
    api_key = getpass("Alpaca API key (hidden): ").strip()
    secret_key = getpass("Alpaca secret key (hidden): ").strip()

    if not api_key or not secret_key:
        raise ValueError("The API key and secret key are both required.")
    return api_key, secret_key


def closing_time(day):
    """Regular close in New York: 13:00 on the usual half days, otherwise 16:00."""
    after_thanksgiving = day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29
    if (day.month, day.day) in [(7, 3), (12, 24)] or after_thanksgiving:
        return time(13, 0)
    return time(16, 0)


def get_closes(client, ticker, feed, end=None):
    """One-minute closing prices from the last 7 days. Only real trades, no filled-in prices."""
    request = StockBarsRequest(
        symbol_or_symbols=ticker,
        timeframe=TimeFrame.Minute,
        start=datetime.now(timezone.utc) - timedelta(days=7),
        end=end,
        feed=feed,
    )
    bars = client.get_stock_bars(request).df
    return None if bars.empty else bars.loc[ticker]["close"].dropna()


def get_prices(client, ticker):
    """One-minute closes from the newest session with enough data, or None."""
    now = datetime.now(timezone.utc)
    closes = get_closes(client, ticker, DataFeed.IEX)      # one exchange, but up to date

    # IEX skips minutes when nobody trades there. Prices from all exchanges (SIP) have far
    # fewer gaps, and Alpaca's free plan allows them once they are 15 minutes old.
    try:
        all_exchanges = get_closes(client, ticker, DataFeed.SIP, end=now - SIP_DELAY)
    except APIError as error:
        print(f"All-exchange prices unavailable ({error.status_code}), using IEX only")
        all_exchanges = None
    if all_exchanges is not None:
        closes = all_exchanges if closes is None else all_exchanges.combine_first(closes)
    if closes is None:
        return None

    closes = closes[closes.index <= now - timedelta(minutes=1)]   # drop an unfinished bar
    closes = closes.tz_convert("America/New_York")

    # Never mix days: the overnight jump would distort the fit
    for day in sorted(set(closes.index.date), reverse=True):
        session = closes[closes.index.date == day]
        times = session.index.time
        session = session[(times >= time(9, 30)) & (times < closing_time(day))]
        if len(session) >= FIT_SIZE + 1:
            return session
    return None


def analyze(prices):
    """Run the ou.py and signals.py functions on real prices."""
    prices = np.array(prices, dtype=float)
    price = prices[-1]
    history = prices[-(FIT_SIZE + 1):-1]     # the newest price is left out of the fit

    result = {"price": price, "signal": "HOLD", "usable": False}
    if np.ptp(history) == 0:                 # price never moved, nothing to fit
        return result

    mu, b, s, half_life = fit_ou(history)
    result.update(mu=mu, b=b, s=s, half_life=half_life)
    if not is_usable(history, b, half_life):
        return result

    z = z_score(price, mu, b, s)
    sigma_eq = s / np.sqrt(1 - b**2)
    expected_move = (mu - price) / 2         # expected travel in one half-life

    mu_change = 0
    if len(prices) >= FIT_SIZE + 1 + MU_LOOKBACK:
        old_history = prices[-(FIT_SIZE + 1 + MU_LOOKBACK):-(1 + MU_LOOKBACK)]
        if np.ptp(old_history) > 0:
            old_mu, old_b, _, _ = fit_ou(old_history)
            if 0 < old_b < 1:                # otherwise the old mean is meaningless
                mu_change = mu - old_mu

    signal = get_signal(z, expected_move, 0, mu_change, mu_limit=sigma_eq)   # 0 = no cost check
    result.update(usable=True, z=z, sigma_eq=sigma_eq,
                  expected_move=expected_move, mu_change=mu_change, signal=signal)
    return result


def is_live(prices):
    return datetime.now(timezone.utc) - prices.index[-1] <= MAX_AGE


def print_report(ticker, prices, result):
    last_time = prices.index[-1]
    print(f"\n{ticker} as of {last_time:%a %b %d %Y, %H:%M} New York time")
    if not is_live(prices):
        print("Note: this is past data, not a live price.")

    labels = [
        ("price", "Price"), ("mu", "Mean (mu)"), ("b", "b"), ("s", "s"),
        ("half_life", "Half-life (min)"), ("sigma_eq", "sigma_eq"), ("z", "z-score"),
        ("expected_move", "Expected move"), ("mu_change", "Change in mu"),
    ]
    for key, label in labels:
        if key in result:
            print(f"{label:<17}{result[key]:.4f}")

    if not result["usable"]:
        print("No reliable pull back to a mean, so there is no trade signal.")
    print("Signal:", result["signal"])


def wait_for_next_minute():
    """Wait for the next price. Returns True early if a stock is chosen on the page."""
    now = datetime.now()
    return ticker_chosen.wait(65 - now.second)   # 5 seconds past the minute, so the new bar is ready


def run_bot(client, ticker, show):
    """Check once a minute until a live BUY or SELL hits, or another stock is chosen.
    show() updates the web page."""

    def report(badge, status, prices=None, result=None):
        print(f"{datetime.now():%H:%M}  {ticker}  {badge}  {status}")
        show({"ticker": ticker, "badge": badge, "status": status, "prices": prices, "result": result})

    first_check = True
    while True:
        try:
            prices = get_prices(client, ticker)
        except APIError as error:
            if error.status_code in (401, 403):
                report("ERROR", "Alpaca rejected those keys. Stop main.py and try again.")
                return
            if error.status_code in (400, 404, 422):
                report("ERROR", "Alpaca didn't accept that request. Check the ticker.")
                return
            report("RETRYING", f"Alpaca error {error.status_code}, trying again next minute")
        except RequestException:
            report("RETRYING", "Connection problem, trying again next minute")
        else:
            if ticker_chosen.is_set():       # switched while prices were loading
                return
            if prices is None:
                if first_check:
                    report("ERROR", "Not enough one-minute prices. Check the ticker or pick a busier stock.")
                    return
                report("WAITING", "Not enough live prices yet")
            else:
                result = analyze(prices)
                as_of = f"{prices.index[-1]:%a %b %d, %H:%M} New York"
                if not is_live(prices):      # show old prices, but never alert on them
                    report("WAITING", f"Past data from {as_of}. Waiting for enough live prices.",
                           prices, result)
                elif result["signal"] == "HOLD":
                    report("HOLD", f"As of {as_of}", prices, result)
                else:
                    report(result["signal"], f"Alert hit {as_of}. Press Track to start again.", prices, result)
                    print("\a")             # makes a sound
                    print_report(ticker, prices, result)
                    return
            first_check = False
        if wait_for_next_minute():
            return


def main():
    try:
        api_key, secret_key = ask_keys()
    except ValueError as error:
        print("Bad input:", error)
        return

    client = StockHistoricalDataClient(api_key, secret_key)   # prices only, can't trade
    start_screener()
    print("Choose a stock on the page. Press Ctrl+C here to stop.")
    try:
        while True:
            run_bot(client, wait_for_ticker(), update_page)
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
