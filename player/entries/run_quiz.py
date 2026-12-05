"""PyInstaller entry for the quiz service (Player build). Usage: quiz <port>"""

import sys

import uvicorn

from quiz.main import app

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), access_log=False, log_level="warning")
