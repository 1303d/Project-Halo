# Starts Halo from source under the watchdog (restarts it after a crash). Halo.exe has the same built in.
import os, sys
import watchdog

HERE = os.path.dirname(os.path.abspath(__file__))
watchdog.run([sys.executable, os.path.join(HERE, "halo.py")], cwd=HERE)
