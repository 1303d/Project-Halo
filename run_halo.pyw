# Watchdog: starts Halo and restarts it if it ever crashes. "Quit Halo" exits normally (code 0) and stops it.
import os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
crashes = []
while True:
    code = subprocess.call([sys.executable, os.path.join(HERE, "halo.py")], cwd=HERE)
    if code == 0:
        break  # normal quit
    now = time.time()
    crashes = [t for t in crashes if now - t < 600] + [now]
    if len(crashes) > 5:
        break  # crashing again and again: stop instead of looping forever
    time.sleep(2)
