import logging
import re
import threading
import webbrowser

from flask import Flask, jsonify, render_template, request
from werkzeug.serving import make_server

app = Flask(__name__, template_folder="template")

CHART_MINUTES = 60
state = {"ticker": None, "badge": "OFF", "status": "Run main.py to start the tracker."}
lock = threading.Lock()                # the page and the bot both change state
ticker_chosen = threading.Event()      # goes off when Track is pressed on the page


@app.route("/")
@app.route("/page")
def index():
    return render_template("index.html")


@app.route("/state")
def get_state():
    """The page asks for this every 2 seconds."""
    return jsonify(state)


@app.route("/ticker", methods=["POST"])
def set_ticker():
    """The page sends the stock typed into the box here."""
    global state
    ticker = str(request.get_json().get("ticker", "")).strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", ticker):
        return jsonify(error="Enter a stock ticker, such as KO or BRK.B."), 400

    with lock:
        if state["badge"] == "OFF":      # screener.py is running without main.py
            state = {**state, "ticker": ticker}
        else:
            state = {"ticker": ticker, "badge": "LOADING", "status": "Getting prices from Alpaca."}
        ticker_chosen.set()
    return jsonify(state)


def wait_for_ticker():
    """Wait until a stock is chosen on the page, then return it."""
    ticker_chosen.wait()
    with lock:
        ticker_chosen.clear()
        return state["ticker"]


def update_page(info):
    """main.py calls this after every check."""
    global state
    with lock:
        if info["ticker"] != state["ticker"]:
            return                       # the user has already switched to another stock
        new = {**state, "badge": info["badge"], "status": info["status"]}
        if info["prices"] is not None:   # on a failed check, keep the last numbers
            result = info["result"]
            new["price"] = float(result["price"])
            new["prices"] = [float(p) for p in info["prices"][-CHART_MINUTES:]]
            new["times"] = [f"{t:%H:%M}" for t in info["prices"].index[-CHART_MINUTES:]]
            for key in ("mu", "z", "sigma_eq", "half_life", "expected_move"):
                new[key] = float(result[key]) if result["usable"] else None
        state = new


def start_screener():
    """Open the page. The stock is chosen there."""
    global state
    state = {"ticker": None, "badge": "READY", "status": "Type a stock ticker at the top and press Track."}
    logging.getLogger("werkzeug").setLevel(logging.ERROR)     # keep the terminal readable
    server = make_server("127.0.0.1", 0, app, threaded=True)  # 0 = pick any free port
    threading.Thread(target=server.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{server.server_port}/page"
    print("Your page:", url)
    webbrowser.open(url)


if __name__ == "__main__":
    app.run(port=5001, debug=True)    # macOS often uses port 5000 for AirPlay
