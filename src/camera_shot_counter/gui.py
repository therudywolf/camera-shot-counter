"""Tk window: lists connected cameras and their shot counts, in a light or dark theme."""

from __future__ import annotations

import threading
import tkinter as tk
from importlib import resources
from tkinter import font as tkfont
from tkinter import ttk

from . import __version__, settings, theme
from .cli import UNIT_LABELS, format_count
from .scanner import CameraReport, scan


class App:
    def __init__(self, root: tk.Tk, transport: str = 'auto'):
        self.root = root
        self.transport = transport
        family = tkfont.nametofont('TkDefaultFont').actual('family')
        self.fonts = {'title': (family, 18, 'bold'), 'model': (family, 13, 'bold'),
                      'count': (family, 24, 'bold'), 'body': (family, 10), 'small': (family, 9),
                      'button': (family, 10, 'bold')}
        # Fonts are sized in points and follow the display scaling; wrap widths must too.
        self.wrap = tkfont.Font(family=family, size=10).measure('0' * 64)
        self.reports: list[CameraReport] | None = None  # None until the first scan finishes
        self.warnings: list[str] = []
        self.error = ''
        self.status_text = ''
        self.scanning = False

        root.title('Счётчик кадров')
        self.icon = self._load_icon()
        if self.icon is not None:
            root.iconphoto(True, self.icon)
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self.apply_theme(settings.load().get('theme', 'system'))
        root.after(150, self.refresh)

    @staticmethod
    def _load_icon() -> tk.PhotoImage | None:
        try:
            with resources.as_file(resources.files('camera_shot_counter') / 'assets' / 'icon.png') as path:
                return tk.PhotoImage(file=str(path))
        except (tk.TclError, FileNotFoundError):
            return None

    def apply_theme(self, choice: str) -> None:
        """Rebuild the window in 'light', 'dark' or the 'system' colors."""
        self.dark = choice == 'dark' or (choice == 'system' and theme.system_prefers_dark())
        self.c = c = theme.DARK if self.dark else theme.LIGHT
        self.root.configure(bg=c['bg'])
        accent_states = [('disabled', c['button_disabled']), ('active', c['button_active'])]
        self.style.configure('Accent.TButton', padding=(16, 7), font=self.fonts['button'], focusthickness=0,
                             background=c['button'], foreground='#ffffff',
                             lightcolor=c['button'], darkcolor=c['button'], bordercolor=c['button'])
        self.style.map('Accent.TButton', background=accent_states, lightcolor=accent_states,
                       darkcolor=accent_states, bordercolor=accent_states,
                       foreground=[('disabled', c['button_text_disabled'])])
        self.style.configure('Ghost.TButton', padding=(12, 7), font=self.fonts['body'], focusthickness=0,
                             background=c['bg'], foreground=c['muted'],
                             lightcolor=c['bg'], darkcolor=c['bg'], bordercolor=c['border'])
        self.style.map('Ghost.TButton', background=[('active', c['card'])], lightcolor=[('active', c['card'])],
                       darkcolor=[('active', c['card'])], foreground=[('active', c['text'])])
        for child in self.root.winfo_children():
            child.destroy()
        self._build()
        if self.reports is not None:
            self._render()
        theme.set_dark_title_bar(self.root, self.dark)

    def toggle_theme(self) -> None:
        choice = 'light' if self.dark else 'dark'
        settings.save({**settings.load(), 'theme': choice})
        self.apply_theme(choice)

    def _build(self) -> None:
        c = self.c
        header = tk.Frame(self.root, bg=c['bg'])
        header.pack(fill='x', padx=24, pady=(20, 2))
        tk.Label(header, text='Счётчик кадров', font=self.fonts['title'], bg=c['bg'], fg=c['text']).pack(side='left')
        self.button = ttk.Button(header, text='Обновить', style='Accent.TButton', command=self.refresh)
        self.button.pack(side='right')
        if self.scanning:
            self.button.state(['disabled'])
        ttk.Button(header, text='Светлая тема' if self.dark else 'Тёмная тема', style='Ghost.TButton',
                   command=self.toggle_theme).pack(side='right', padx=(0, 10))
        tk.Label(self.root, text='Подключите камеру по USB, включите её и нажмите «Обновить».',
                 font=self.fonts['body'], bg=c['bg'], fg=c['muted']).pack(anchor='w', padx=24)

        # Keeps the window as wide as the text column even with no cards, so the header never gets cramped.
        tk.Frame(self.root, width=self.wrap + 48, height=0, bg=c['bg']).pack()
        self.cards = tk.Frame(self.root, bg=c['bg'])
        self.cards.pack(fill='both', expand=True, padx=24, pady=12)
        self.status = tk.Label(self.root, text=self.status_text, bg=c['bg'], fg=c['muted'], anchor='w',
                               justify='left', wraplength=self.wrap, font=self.fonts['small'])
        self.status.pack(fill='x', padx=24, pady=(0, 14))
        self.root.update_idletasks()
        self.root.minsize(self.root.winfo_reqwidth(), self.root.winfo_reqheight())

    def refresh(self) -> None:
        self.scanning = True
        self.button.state(['disabled'])
        self._set_status('Ищу камеры…')
        threading.Thread(target=self._scan, daemon=True).start()

    def _scan(self) -> None:
        warnings: list[str] = []
        try:
            reports, error = scan(transport=self.transport, warnings=warnings), ''
        except Exception as e:  # e.g. libusb missing: show it instead of dying silently
            reports, error = [], str(e) or type(e).__name__
        self.root.after(0, self._finish, reports, warnings, error)

    def _finish(self, reports: list[CameraReport], warnings: list[str], error: str) -> None:
        self.scanning = False
        self.reports, self.warnings, self.error = reports, warnings, error
        self.button.state(['!disabled'])
        self._render()

    def _set_status(self, text: str) -> None:
        self.status_text = text
        self.status.config(text=text)

    def _render(self) -> None:
        for child in self.cards.winfo_children():
            child.destroy()
        if self.error:
            self._message(f'Ошибка: {self.error}', self.c['error'])
        elif not self.reports:
            self._message('Камеры не найдены. Проверьте кабель и что камера включена.', self.c['muted'])
        for report in self.reports:
            self._card(report)
        notices = list(dict.fromkeys(n for r in self.reports for n in r.notices))
        self._set_status('  '.join([f'Найдено камер: {len(self.reports)}.', *notices, *self.warnings,
                                    f'Версия {__version__}.']))
        self.root.geometry('')  # fit the window to the new list of cameras

    def _message(self, text: str, color: str) -> None:
        tk.Label(self.cards, text=text, font=self.fonts['body'], bg=self.c['bg'], fg=color,
                 wraplength=self.wrap, justify='left').pack(anchor='w', pady=8)

    def _card(self, report: CameraReport) -> None:
        c = self.c
        card = tk.Frame(self.cards, bg=c['card'], highlightbackground=c['border'], highlightthickness=1)
        card.pack(fill='x', pady=6)
        inner = tk.Frame(card, bg=c['card'])
        inner.pack(fill='x', padx=18, pady=14)
        tk.Label(inner, text=report.title, font=self.fonts['model'], bg=c['card'], fg=c['text']).pack(anchor='w')
        reading = report.reading
        if reading:
            line = tk.Frame(inner, bg=c['card'])
            line.pack(anchor='w', pady=(4, 0))
            tk.Label(line, text=format_count(reading), font=self.fonts['count'], bg=c['card'],
                     fg=c['accent']).pack(side='left')
            tk.Label(line, text=UNIT_LABELS[reading.unit], font=self.fonts['body'], bg=c['card'],
                     fg=c['muted']).pack(side='left', padx=(10, 0), pady=(10, 0))
            if reading.note:
                tk.Label(inner, text=reading.note, font=self.fonts['body'], bg=c['card'], fg=c['muted'],
                         wraplength=self.wrap, justify='left').pack(anchor='w', pady=(6, 0))
        else:
            tk.Label(inner, text=report.error, font=self.fonts['body'], bg=c['card'], fg=c['error'],
                     wraplength=self.wrap, justify='left').pack(anchor='w', pady=(6, 0))
        facts = [f'прошивка {report.firmware}' if report.firmware else '', report.port]
        if reading:
            facts += [f'{k.lower()}: {v}' for k, v in reading.details.items() if k != 'Сырые данные']
        tk.Label(inner, text='  ·  '.join(f for f in facts if f), font=self.fonts['small'], bg=c['card'],
                 fg=c['muted'], wraplength=self.wrap, justify='left').pack(anchor='w', pady=(10, 0))


def run_gui(transport: str = 'auto') -> int:
    root = tk.Tk(className='camera-shot-counter')
    App(root, transport)
    root.mainloop()
    return 0
