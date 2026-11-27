# Watchdog: runs Halo and restarts it if it ever crashes. "Quit Halo" exits normally (code 0) and stops it.
# Kept tiny (no Qt imports) so the watching process starts instantly and uses almost no memory.
import subprocess, time


def run(cmd, cwd=None):
    crashes = []
    while True:
        if subprocess.call(cmd, cwd=cwd) == 0:
            return  # normal quit (or another Halo is already running)
        now = time.time()
        crashes = [t for t in crashes if now - t < 600] + [now]
        if len(crashes) > 5:
            return  # crashing again and again: stop instead of looping forever
        time.sleep(2)
