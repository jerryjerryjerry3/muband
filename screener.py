import logging
import threading
import webbrowser

from flask import Flask, render_template
from werkzeug.serving import make_server

app = Flask(__name__, template_folder="template")
app.config["TICKER"] = "SPY"      # only used when you run screener.py by itself


@app.route("/")
@app.route("/page")
def index():
    return render_template("index.html", ticker=app.config["TICKER"])


def start_screener(ticker):
    """Open the chart page for this ticker. main.py calls this with the user's input."""
    app.config["TICKER"] = ticker
    logging.getLogger("werkzeug").setLevel(logging.ERROR)     # keep the terminal readable
    server = make_server("127.0.0.1", 0, app, threaded=True)  # 0 = pick any free port
    threading.Thread(target=server.serve_forever, daemon=True).start()

    url = f"http://127.0.0.1:{server.server_port}/page"
    print("Chart page:", url)
    webbrowser.open(url)


if __name__ == "__main__":
    app.run(port=5001, debug=True)    # macOS often uses port 5000 for AirPlay
