# Entry point of the packaged Halo.exe.
# Halo.exe          -> small watchdog that starts "Halo.exe --child" and restarts it after a crash
# Halo.exe --child  -> the notch itself
# (The watchdog branch never imports Qt, so the watching process stays tiny.)
import sys

if getattr(sys, "frozen", False) and "--child" not in sys.argv:
    import watchdog
    watchdog.run([sys.executable, "--child"])
else:
    import halo
    halo.main()
