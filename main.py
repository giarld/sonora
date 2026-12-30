import multiprocessing
import os
import sys


def main():
    multiprocessing.freeze_support()
    os.environ["NEUTTS_TELEMETRY"] = "0"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    from studio import data_home, i18n

    i18n.load(data_home())
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    if args:
        from studio.cli import cli

        return cli(args)
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import ctypes

        # Keep inherited terminals intact. Hide only a private console created by Explorer.
        kernel = ctypes.windll.kernel32
        if kernel.GetConsoleProcessList((ctypes.c_ulong * 2)(), 2) == 1:
            ctypes.windll.user32.ShowWindow(kernel.GetConsoleWindow(), 0)
    from studio.desktop import start

    start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
