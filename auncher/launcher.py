
import os
import sys
import subprocess

GAME_FILE = "miami_vice_v7.py"

def main():
    folder = os.path.dirname(os.path.abspath(__file__))
    game = os.path.join(folder, GAME_FILE)

    if not os.path.exists(game):
        input("Game file not found! Press Enter...")
        return

    subprocess.Popen([sys.executable, game], cwd=folder)

if __name__ == "__main__":
    main()
