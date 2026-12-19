"""Local launcher. Reuse a running instance, otherwise start the project server."""
import json
import os
from pathlib import Path
import urllib.request
import webbrowser

from atlas import Atlas, ROOT, serve


def main():
    os.chdir(ROOT)
    url = "http://127.0.0.1:8765"
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with client.open(url+"/api/config", timeout=2) as response:
            if "case_question" in json.load(response):
                webbrowser.open(url)
                return
    except (OSError,ValueError):
        pass
    profile = Path("local-models.json")
    if profile.is_file() and not os.getenv("ATLAS_MODELS"):
        os.environ["ATLAS_MODELS"] = profile.read_text(encoding="utf-8-sig")
    app = Atlas("atlas.sqlite3")
    server = serve(app,8765)
    print("Tryce Research -> "+url+"\nKeep this window open. Press Ctrl+C to stop.",flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.pool.shutdown()
        app.db.close()


if __name__ == "__main__":
    main()
