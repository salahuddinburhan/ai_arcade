"""PyInstaller entry for the gateway service (Player build). Usage: gateway <port>"""

import sys

import uvicorn

from gateway.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), access_log=False, log_level="warning")
