import threading
import webbrowser

import uvicorn

HOST = "127.0.0.1"
PORT = 8001

if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}/edit/"
    print(f"✏️  Editing the site at {url} (Ctrl+C to stop)")
    threading.Timer(1, webbrowser.open, [url]).start()
    uvicorn.run("editor.server:app", host=HOST, port=PORT, log_level="warning")
