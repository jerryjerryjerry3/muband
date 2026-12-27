import logging
import threading
import webbrowser
from pathlib import Path

from flask import Flask, jsonify, render_template
from werkzeug.serving import make_server

app = Flask(__name__, template_folder="template")
app.config["TICKER"] = None       # set by main.py

# main.py saves your last ticker here, so screener.py can also use it when run by itself
TICKER_FILE = Path(__file__).with_name("last_ticker.txt")

CHART_MINUTES = 60
state = {"badge": "OFF", "status": "Run main.py to start the tracker."}


@app.route("/")
@app.route("/page")
def index():
    ticker = app.config["TICKER"]
    if ticker is None and TICKER_FILE.exists():
        ticker = TICKER_FILE.read_text().strip()
    if not ticker:
        return "No stock chosen yet. Run main.py, enter a ticker, then refresh this page."
    return render_template("index.html", ticker=ticker)


@app.route("/state")
def get_state():
    """The page asks for this every 2 seconds."""
    return jsonify(state)


def update_page(info):
    """main.py calls this after every check."""
    global state
    new = {**state, "badge": info["badge"], "status": info["status"]}
    if info["prices"] is not None:       # on a failed check, keep the last numbers
        result = info["result"]
        new["price"] = float(result["price"])
        new["prices"] = [float(p) for p in info["prices"][-CHART_MINUTES:]]
        new["times"] = [f"{t:%H:%M}" for t in info["prices"].index[-CHART_MINUTES:]]
        for key in ("mu", "z", "sigma_eq", "half_life", "expected_move"):
            new[key] = float(result[key]) if result["usable"] else None
    state = new


def start_screener(ticker):
    """Open the chart page for this ticker. main.py calls this with the user's input."""
    global state
    state = {"badge": "LOADING", "status": "Getting prices from Alpaca."}
    app.config["TICKER"] = ticker
    TICKER_FILE.write_text(ticker)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)     # keep the terminal readable
    server = make_server("127.0.0.1", 0, app, threaded=True)  # 0 = pick any free port
    threading.Thread(target=server.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{server.server_port}/page"
    print("Your page:", url)
    webbrowser.open(url)


if __name__ == "__main__":
    app.run(port=5001, debug=True)    # macOS often uses port 5000 for AirPlay
