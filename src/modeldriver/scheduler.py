#!/usr/bin/env python
"""
Scheduler: Runs forecasts once per hour.

Starts immediately on launch, then repeats every 3600 seconds (1 hour).
Uses subprocess to run the model driver script.
"""
import time
import subprocess
from datetime import datetime

CMD = [
    "uv",
    "run",
    "python",
    "src/modeldriver/modeldriver.py",
]


def run_forecast_once():
    """Execute the forecast job and log results."""
    start = datetime.utcnow().isoformat()
    print(f"[scheduler] {start} Running forecast job")
    
    result = subprocess.run(CMD, check=False)
    
    end = datetime.utcnow().isoformat()
    if result.returncode == 0:
        print(f"[scheduler] {end} Forecast job OK")
    else:
        print(
            f"[scheduler] {end} Forecast job FAILED "
            f"(exit code {result.returncode})"
        )


def main():
    """Main scheduler loop."""
    print("[scheduler] Starting forecast scheduler")
    print(f"[scheduler] Command: {' '.join(CMD)}")
    print("[scheduler] Running every 3600 seconds (1 hour)")
    
    # Run immediately on startup
    run_forecast_once()
    
    # Run every hour thereafter
    while True:
        time.sleep(3600)
        run_forecast_once()


if __name__ == "__main__":
    main()