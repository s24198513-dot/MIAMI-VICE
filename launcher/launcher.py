import json
import tkinter as tk
from tkinter import messagebox
from urllib.request import urlopen, Request

APP_NAME = "MIAMI VICE"
APP_VERSION = "0.1.0"
MANIFEST_URL = "https://raw.githubusercontent.com/s24198513-dot/MIAMI-VICE/main/version.json"

BG = "#10131d"
PANEL = "#1b2030"
PINK = "#ff4f9a"
TEXT = "#f4f4f7"
MUTED = "#aeb5c5"

class Launcher:
    def __init__(self, root):
        self.root = root
        root.title(f"{APP_NAME} Launcher")
        root.geometry("760x470")
        root.minsize(650, 420)
        root.configure(bg=BG)

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=28, pady=(24, 12))
        tk.Label(header, text="MIAMI VICE", font=("Arial", 27, "bold"),
                 fg=PINK, bg=BG).pack(anchor="w")
        tk.Label(header, text="GAME LAUNCHER", font=("Arial", 9, "bold"),
                 fg=MUTED, bg=BG).pack(anchor="w")

        panel = tk.Frame(root, bg=PANEL, padx=24, pady=22)
        panel.pack(fill="both", expand=True, padx=28, pady=12)

        tk.Label(panel, text="Добро пожаловать в Майами",
                 font=("Arial", 20, "bold"), fg=TEXT, bg=PANEL).pack(anchor="w")
        tk.Label(panel, text="Мы готовим первую игровую версию MIAMI VICE.",
                 font=("Arial", 11), fg=MUTED, bg=PANEL).pack(anchor="w", pady=(8, 22))

        self.status = tk.Label(panel, text="Проверка информации о версии...",
                               font=("Arial", 10), fg=MUTED, bg=PANEL)
        self.status.pack(anchor="w", pady=(0, 16))

        self.play = tk.Button(panel, text="ИГРА В РАЗРАБОТКЕ", state="disabled",
                              font=("Arial", 11, "bold"), bg="#34394b", fg="#d5d8e2",
                              disabledforeground="#d5d8e2", relief="flat",
                              padx=22, pady=12)
        self.play.pack(anchor="w")

        footer = tk.Frame(root, bg=BG)
        footer.pack(fill="x", padx=28, pady=(4, 18))
        tk.Label(footer, text=f"Версия лаунчера {APP_VERSION}",
                 font=("Arial", 9), fg=MUTED, bg=BG).pack(side="left")
        tk.Button(footer, text="Проверить обновления", command=self.check_version,
                  font=("Arial", 9), bg=BG, fg=PINK, activebackground=BG,
                  activeforeground=TEXT, relief="flat").pack(side="right")

        self.check_version()

    def check_version(self):
        self.status.config(text="Проверяем доступность обновлений...")
        self.root.update_idletasks()
        try:
            req = Request(MANIFEST_URL, headers={"User-Agent": "MIAMI-VICE-Launcher"})
            with urlopen(req, timeout=8) as response:
                data = json.loads(response.read().decode("utf-8"))
            state = data.get("status", "development")
            latest = data.get("version", "unknown")
            if state == "development":
                self.status.config(text=f"Лаунчер подключён. Версия игры: {latest}. Игра пока в разработке.")
            else:
                self.status.config(text=f"Доступна информация о версии игры: {latest}.")
        except Exception:
            self.status.config(text="Не удалось проверить сервер версий. Проверьте подключение к интернету.")

if __name__ == "__main__":
    root = tk.Tk()
    Launcher(root)
    root.mainloop()
