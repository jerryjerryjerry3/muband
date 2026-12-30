# Muband

Muband is a stock alert bot that looks for mean reversion: when a price
drifts unusually far from its average and may move back toward it.

## How it works
1. Pulls stock market data from the Alpaca API
2. Models prices with the Ornstein–Uhlenbeck process to estimate the
   long-run average and how quickly prices tend to return to it
3. Sends an alert when a price has drifted far enough from that average

## Why I built it
I wanted to learn how quantitative trading signals work by building one
myself, from the data to the model to the alerts.

## Disclaimer
This is an educational project, not financial advice. Muband sends alerts
only and does not place trades.
