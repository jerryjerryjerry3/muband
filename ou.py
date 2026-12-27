import numpy as np
def simulate_ou(mu, b, s, n):
    prices = [mu]
    for i in range(n - 1):
        now = prices[-1]
        gap = now - mu
        z = np.random.normal()
        next_price = mu + gap * b + s * z
        prices.append(next_price)
    return prices

def fit_ou(prices):
    prices = np.array(prices)
    now = prices[-1]
    nxt = prices[1:]

    b, a = np.polyfit(prices[:-1], nxt, 1)
    mu = a / (1 - b)

    predicted = mu + (now - mu) * b
    errors = nxt - (mu + (prices[:-1] - mu) * b)
    s = np.std(errors)

    if 0 < b < 1:
        half_life = -np.log(2) / np.log(b)
    else:
        half_life = np.inf
    return mu, b, s, half_life

def z_score(price, mu, b, s):
    sigma_eq = s / np.sqrt(1 - b**2)  # s divided by the square root of (1 - b squared)
    return (price - mu) / sigma_eq if sigma_eq != 0 else 0  # gap from the mean, divided by sigma_eq

if __name__ == "__main__":
    print(z_score(99.36, 100, 0.95, 0.10))   # about -1.998
    print(z_score(100, 100, 0.95, 0.10))     # 0