import json
import tkinter as tk
from urllib.request import urlopen, Request

APP_NAME = "MIAMI VICE"
APP_VERSION = "0.1.1"
MANIFEST_URL = "https://raw.githubusercontent.com/s24198513-dot/MIAMI-VICE/main/version.json"

BG = "#10131d"
PANEL = "#1b2030"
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
    },
}

class Launcher:
    def __init__(self, root):
        self.root = root
        self.language = "en"
        root.title(f"{APP_NAME} Launcher")
        root.geometry("760x470")
        root.minsize(650, 420)
        root.configure(bg=BG)

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=28, pady=(24, 12))
        tk.Label(header, text="MIAMI VICE", font=("Arial", 27, "bold"),
                 fg=PINK, bg=BG).pack(side="left")
        self.lang_button = tk.Button(
            header, text="EN | RU", command=self.toggle_language,
            font=("Arial", 10, "bold"), bg=PANEL, fg=TEXT,
            activebackground=PANEL, activeforeground=PINK, relief="flat",
            padx=12, pady=6
        )
        self.lang_button.pack(side="right")

        self.subtitle = tk.Label(header, text="", font=("Arial", 9, "bold"),
                                 fg=MUTED, bg=BG)
        self.subtitle.pack(anchor="w")

        panel = tk.Frame(root, bg=PANEL, padx=24, pady=22)
        panel.pack(fill="both", expand=True, padx=28, pady=12)

        self.welcome = tk.Label(panel, text="", font=("Arial", 20, "bold"),
                                fg=TEXT, bg=PANEL)
        self.welcome.pack(anchor="w")
        self.description = tk.Label(panel, text="", font=("Arial", 11),
                                    fg=MUTED, bg=PANEL, wraplength=650, justify="left")
        self.description.pack(anchor="w", pady=(8, 22))

        self.status = tk.Label(panel, text="", font=("Arial", 10),
                               fg=MUTED, bg=PANEL, wraplength=650, justify="left")
        self.status.pack(anchor="w", pady=(0, 16))

        self.play = tk.Button(panel, text="", state="disabled",
                              font=("Arial", 11, "bold"), bg="#34394b", fg="#d5d8e2",
                              disabledforeground="#d5d8e2", relief="flat",
                              padx=22, pady=12)
        self.play.pack(anchor="w")

        footer = tk.Frame(root, bg=BG)
        footer.pack(fill="x", padx=28, pady=(4, 18))
        self.version_label = tk.Label(footer, text="", font=("Arial", 9),
                                      fg=MUTED, bg=BG)
        self.version_label.pack(side="left")
        self.check_button = tk.Button(
            footer, text="", command=self.check_version,
            font=("Arial", 9), bg=BG, fg=PINK, activebackground=BG,
            activeforeground=TEXT, relief="flat"
        )
        self.check_button.pack(side="right")

        self.apply_language()
        self.check_version()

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
        self.lang_button.config(text="EN | RU")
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
