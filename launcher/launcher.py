import json
import tkinter as tk
from pathlib import Path
from urllib.request import urlopen, Request

APP_NAME = "MIAMI VICE"
APP_VERSION = "0.2.0"
MANIFEST_URL = "https://raw.githubusercontent.com/s24198513-dot/MIAMI-VICE/main/version.json"

ROOT_DIR = Path(__file__).resolve().parent
BACKGROUND_PATH = ROOT_DIR / "assets" / "background.png"

BG = "#10131d"
PANEL = "#171a25"
PINK = "#ff4f9a"
TEXT = "#f4f4f7"
MUTED = "#aeb5c5"

LANG = {
    "ru": {
        "subtitle": "ИГРОВОЙ ЛАУНЧЕР",
        "welcome": "Добро пожаловать в Майами",
        "description": "Мы готовим первую игровую версию MIAMI VICE.",
        "checking": "Проверяем наличие обновлений...",
        "connected": "Лаунчер подключён. Версия игры: {version}. Игра пока в разработке.",
        "available": "Доступна информация о версии игры: {version}.",
        "offline": "Не удалось проверить обновления. Проверьте подключение к интернету.",
        "development": "ИГРА В РАЗРАБОТКЕ",
        "check": "Проверить обновления",
        "launcher_version": "Версия лаунчера {version}",
        "asset_missing": "Фон не найден — положите background.png в папку assets.",
    },
    "en": {
        "subtitle": "GAME LAUNCHER",
        "welcome": "Welcome to Miami",
        "description": "We're preparing the first playable version of MIAMI VICE.",
        "checking": "Checking for updates...",
        "connected": "Launcher connected. Game version: {version}. The game is still in development.",
        "available": "Game version information available: {version}.",
        "offline": "Couldn't check for updates. Please check your internet connection.",
        "development": "GAME IN DEVELOPMENT",
        "check": "Check for updates",
        "launcher_version": "Launcher version {version}",
        "asset_missing": "Background not found — place background.png inside the assets folder.",
    },
}


class Launcher:
    def __init__(self, root):
        self.root = root
        self.language = "en"
        self.background_image = None

        root.title(f"{APP_NAME} Launcher")
        root.geometry("1000x560")
        root.minsize(820, 500)
        root.configure(bg=BG)

        self.left = tk.Frame(root, bg=BG, width=590)
        self.left.pack(side="left", fill="both", expand=True)
        self.left.pack_propagate(False)

        self.right = tk.Frame(root, bg=PANEL, width=410, padx=30, pady=26)
        self.right.pack(side="right", fill="both")
        self.right.pack_propagate(False)

        self.background_label = tk.Label(self.left, bg=BG)
        self.background_label.pack(fill="both", expand=True)

        self.logo = tk.Label(
            self.left, text="MIAMI VICE", font=("Arial", 34, "bold"),
            fg=PINK, bg=BG
        )
        self.logo.place(x=28, y=24)

        self.lang_button = tk.Button(
            self.right, text="EN | RU", command=self.toggle_language,
            font=("Arial", 10, "bold"), bg="#292d3b", fg=TEXT,
            activebackground="#292d3b", activeforeground=PINK,
            relief="flat", padx=12, pady=7
        )
        self.lang_button.pack(anchor="e")

        self.subtitle = tk.Label(
            self.right, text="", font=("Arial", 9, "bold"),
            fg=PINK, bg=PANEL
        )
        self.subtitle.pack(anchor="w", pady=(34, 8))

        self.welcome = tk.Label(
            self.right, text="", font=("Arial", 22, "bold"),
            fg=TEXT, bg=PANEL, wraplength=340, justify="left"
        )
        self.welcome.pack(anchor="w")

        self.description = tk.Label(
            self.right, text="", font=("Arial", 11),
            fg=MUTED, bg=PANEL, wraplength=340, justify="left"
        )
        self.description.pack(anchor="w", pady=(12, 26))

        self.status = tk.Label(
            self.right, text="", font=("Arial", 10),
            fg=MUTED, bg="#222635", padx=14, pady=14,
            wraplength=320, justify="left"
        )
        self.status.pack(fill="x", pady=(0, 22))

        self.play = tk.Button(
            self.right, text="", state="disabled",
            font=("Arial", 11, "bold"), bg="#34394b", fg="#d5d8e2",
            disabledforeground="#d5d8e2", relief="flat",
            padx=18, pady=13
        )
        self.play.pack(fill="x")

        self.check_button = tk.Button(
            self.right, text="", command=self.check_version,
            font=("Arial", 10, "bold"), bg=PINK, fg="#17131d",
            activebackground="#ff78b1", activeforeground="#17131d",
            relief="flat", padx=12, pady=11
        )
        self.check_button.pack(fill="x", pady=(12, 0))

        self.version_label = tk.Label(
            self.right, text="", font=("Arial", 9),
            fg=MUTED, bg=PANEL
        )
        self.version_label.pack(anchor="w", side="bottom", pady=(18, 0))

        self.load_background()
        self.apply_language()
        self.check_version()

    def load_background(self):
        if not BACKGROUND_PATH.exists():
            self.background_label.config(
                text="MIAMI VICE\n\nAdd image: assets/background.png",
                fg=TEXT, font=("Arial", 18, "bold"), justify="center"
            )
            return
        try:
            from PIL import Image, ImageTk
            image = Image.open(BACKGROUND_PATH).convert("RGB")
            image.thumbnail((590, 560), Image.Resampling.LANCZOS)
            self.background_image = ImageTk.PhotoImage(image)
        except ImportError:
            try:
                self.background_image = tk.PhotoImage(file=str(BACKGROUND_PATH))
            except tk.TclError:
                self.background_image = None
        except Exception:
            self.background_image = None

        if self.background_image:
            self.background_label.config(image=self.background_image, text="")
        else:
            self.background_label.config(
                text="MIAMI VICE", fg=TEXT, font=("Arial", 28, "bold")
            )

    def toggle_language(self):
        self.language = "ru" if self.language == "en" else "en"
        self.apply_language()

    def apply_language(self):
        t = LANG[self.language]
        self.subtitle.config(text=t["subtitle"])
        self.welcome.config(text=t["welcome"])
        self.description.config(text=t["description"])
        self.play.config(text=t["development"])
        self.version_label.config(text=t["launcher_version"].format(version=APP_VERSION))
        self.check_button.config(text=t["check"])
        if getattr(self, "last_status_key", None):
            key, values = self.last_status_key
            self.status.config(text=t[key].format(**values))

    def set_status(self, key, **values):
        self.last_status_key = (key, values)
        self.status.config(text=LANG[self.language][key].format(**values))

    def check_version(self):
        self.set_status("checking")
        self.root.update_idletasks()
        try:
            req = Request(MANIFEST_URL, headers={"User-Agent": "MIAMI-VICE-Launcher"})
            with urlopen(req, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))
            state = data.get("status", "development")
            latest = data.get("version", "unknown")
            self.set_status("connected" if state == "development" else "available",
                            version=latest)
        except Exception:
            self.set_status("offline")


if __name__ == "__main__":
    root = tk.Tk()
    Launcher(root)
    root.mainloop()
