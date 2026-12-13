
import os
import sys
import time
import signal
import subprocess

port = os.getenv("PORT", "8000")

api = subprocess.Popen([
    sys.executable, "-m", "uvicorn",
    "app.main:app",
    "--host", "0.0.0.0",
    "--port", port
])

bot = subprocess.Popen([
    sys.executable, "bot.py"
])

try:
    while True:
        if api.poll() is not None:
            raise RuntimeError("API остановился")
        if bot.poll() is not None:
            raise RuntimeError("Telegram-бот остановился")
        time.sleep(2)
except KeyboardInterrupt:
    pass
finally:
    api.terminate()
    bot.terminate()
