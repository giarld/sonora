import multiprocessing
import os
import sys
from contextlib import contextmanager, redirect_stderr, redirect_stdout


@contextmanager
def cli_output():
    # A windowed executable has no console of its own. Keep redirected streams
    # and reconnect only missing outputs to the calling terminal.
    if (
        sys.platform != "win32"
        or not getattr(sys, "frozen", False)
        or (sys.stdout is not None and sys.stderr is not None)
    ):
        yield
        return
    import ctypes

    attached = ctypes.windll.kernel32.AttachConsole(-1)  # ATTACH_PARENT_PROCESS
    output = "CONOUT$" if attached else os.devnull
    with (
        open(output, "w", encoding="utf-8", buffering=1) as console,
        redirect_stdout(sys.stdout or console),
        redirect_stderr(sys.stderr or console),
    ):
        yield


def main():
    multiprocessing.freeze_support()
    os.environ["NEUTTS_TELEMETRY"] = "0"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    from studio import data_home, i18n

    i18n.load(data_home())
    args = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    if args:
        with cli_output():
            from studio.cli import cli

            return cli(args)
    from studio.desktop import start

    start()
    return 0


if __name__ == "__main__":
    sys.exit(main())
