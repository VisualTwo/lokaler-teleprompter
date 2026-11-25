"""``python -m teleprompter``."""

import multiprocessing
import sys


def run() -> None:
    multiprocessing.freeze_support()  # Import-Hilfsprozess im gepackten Programm
    from teleprompter.ui.app import main

    sys.exit(main())


if __name__ == "__main__":
    run()
