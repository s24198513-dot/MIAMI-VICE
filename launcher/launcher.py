
import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = os.path.join(ROOT, "miami_vice_v7.py")

def main():
    if not os.path.isfile(GAME):
        input("MIAMI VICE not found! Press Enter...")
        return

    subprocess.Popen(
        [sys.executable, GAME],
        cwd=ROOT
    )

if __name__ == "__main__":
    main()

