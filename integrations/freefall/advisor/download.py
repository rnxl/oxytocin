"""An explicitly confirmed, streaming pull from a discovered private Ollama server."""
import json
import time
import urllib.request
from urllib.parse import urlsplit

from integrations.freefall.discovery import NoRedirect, private_address


def pull(suggestion, emit, cancelled):
    endpoint = urlsplit(suggestion["endpoint"])
    if endpoint.scheme != "http" or not private_address(endpoint.hostname):
        raise ValueError("Model downloads require the discovered private model server")
    url = suggestion["endpoint"].removesuffix("/v1") + "/api/pull"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, data=json.dumps({"model": suggestion["name"], "stream": True}).encode(),
                                     headers={"Content-Type": "application/json"})
    deadline = time.monotonic() + 1800
    emit("discovery", {"phase": "downloading", "message": "Downloading " + suggestion["name"], "detail": "On the model PC · Stop cancels this download request"})
    with opener.open(request, timeout=15) as response:
        while not cancelled() and time.monotonic() < deadline:
            line = response.readline(65537)
            if not line:
                break
            if len(line) > 65536:
                raise ValueError("Download progress exceeded 64 KiB")
            progress = json.loads(line)
            if progress.get("error"):
                raise ValueError(str(progress["error"])[:300])
            if progress.get("status") == "success":
                return
            total, completed = progress.get("total", 0), progress.get("completed", 0)
            detail = f"{completed / total:.0%} of current layer" if total else str(progress.get("status", "Downloading"))
            emit("discovery", {"phase": "downloading", "message": "Downloading " + suggestion["name"], "detail": detail})
    raise ValueError("Download request stopped" if cancelled() else "Download did not finish; try again to resume")
