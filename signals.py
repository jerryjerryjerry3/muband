from statsmodels.tsa.stattools import adfuller


def is_usable(prices, b, half_life):
    p_value = adfuller(prices)[1]
    if 0 < b < 1 and half_life < 60 and p_value < 0.05:
        return True
    else:
        return False


def get_signal(z, expected_move, cost, mu_change, mu_limit):
    if -3.5 <= z <= -2 and expected_move > cost and mu_change >= -mu_limit:
        return "BUY"
    elif 2 <= z <= 3.5 and abs(expected_move) > cost and mu_change <= mu_limit:
        return "SELL"
    else:
        return "HOLD"


def update_state(state, signal, z):
    if state == "ready":
        if signal != "HOLD":
            return "waiting", True      # new stretch: send an alert
        else:
            return "ready", False       # nothing happening
    else:
        if abs(z) < 0.5:
            return "ready", False       # back near the mean: reset
        else:
            return "waiting", False     # still stretched: stay quiet

def check_exit(trade, price, minutes_held):
    z = (price - trade["mu"]) / trade["sigma_eq"]

    if z >= -0.5:
        return "target"      # bounced back near the mean
    elif z <= -3.5:
        return "stop"        # kept falling, model may be broken
    elif minutes_held > 3 * trade["half_life"]:
        return "time"        # taking too long
    else:
        return None          # keep holding

if __name__ == "__main__":
    import numpy as np
    from ou import simulate_ou, fit_ou

    # Test 2.4: is_usable
    ou_passes = 0
    walk_passes = 0

    for i in range(200):
        prices = simulate_ou(100, 0.95, 0.10, 240)
        mu, b, s, half_life = fit_ou(prices)
        if is_usable(prices, b, half_life):
            ou_passes += 1

        walk = simulate_ou(100, 1, 0.10, 240)     # b = 1 means no pull
        mu, b, s, half_life = fit_ou(walk)
        if is_usable(walk, b, half_life):
            walk_passes += 1

    print("OU passed:", ou_passes, "out of 200")
    print("Random walks passed:", walk_passes, "out of 200")

    # Test 2.5: get_signal
    print(get_signal(-2.0,  0.32, 0.05,  0,    0.32))   # BUY
    print(get_signal( 2.4, -0.38, 0.05,  0,    0.32))   # SELL
    print(get_signal(-2.0,  0.03, 0.05,  0,    0.32))   # HOLD
    print(get_signal(-2.5,  0.40, 0.05, -0.50, 0.32))   # HOLD
    print(get_signal(-4.0,  0.64, 0.05,  0,    0.32))   # HOLD
    print(get_signal( 2.5, -0.40, 0.05,  0.50, 0.32))   # HOLD

       # Test 2.6: update_state
    state = "ready"
    for z in [0, -1.5, -2.1, -2.3, -1.9, -2.2, -0.4, -2.5]:
        signal = "BUY" if z <= -2 else "HOLD"
        state, send = update_state(state, signal, z)
        print(z, signal, state, send) 
    # Test 2.6:

        # Test 2.7: check_exit
    trade = {"entry_price": 99.36, "mu": 100, "sigma_eq": 0.32, "half_life": 13.5}
    print(check_exit(trade, 99.90, 20))
    print(check_exit(trade, 98.80, 5))
    print(check_exit(trade, 99.50, 45))
    print(check_exit(trade, 99.50, 10))