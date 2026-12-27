import logging
import threading
import webbrowser
from pathlib import Path

from flask import Flask, render_template
from werkzeug.serving import make_server

app = Flask(__name__, template_folder="template")
app.config["TICKER"] = None       # set by main.py

# main.py saves your last ticker here, so screener.py can also use it when run by itself
TICKER_FILE = Path(__file__).with_name("last_ticker.txt")


@app.route("/")
@app.route("/page")
def index():
    ticker = app.config["TICKER"]
    if ticker is None and TICKER_FILE.exists():
        ticker = TICKER_FILE.read_text().strip()
    if not ticker:
        return "No stock chosen yet. Run main.py, enter a ticker, then refresh this page."
    return render_template("index.html", ticker=ticker)


def start_screener(ticker):
    """Open the chart page for this ticker. main.py calls this with the user's input."""
    app.config["TICKER"] = ticker
    TICKER_FILE.write_text(ticker)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)     # keep the terminal readable
    server = make_server("127.0.0.1", 0, app, threaded=True)  # 0 = pick any free port
    threading.Thread(target=server.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{server.server_port}/page"
    print("Chart page:", url)
    webbrowser.open(url)


if __name__ == "__main__":
    app.run(port=5001, debug=True)    # macOS often uses port 5000 for AirPlay
