"""
LinguaLoop — Language Translation Tool
----------------------------------------
A desktop GUI translator built with CustomTkinter.

Features
    • Clean, modern dark-themed interface
    • Source & target language selection with a one-click swap
    • Live character counter
    • Translation powered by the free Google Translate backend
      (via the `deep-translator` library — no API key required)
    • Copy-to-clipboard button
    • Runs translation in a background thread so the UI never freezes

Author: (your name here)
Internship Project 1 — Task 1
"""

import re
import sys
import threading
import tkinter as tk
from tkinter import messagebox

if sys.platform == "win32":
    # Python 3.13 rewrote platform.win32_ver()/uname() to query WMI under the
    # hood. On some Windows machines that WMI query is extremely slow or
    # hangs outright. customtkinter's dark-mode detector (the `darkdetect`
    # package) calls this on import, which is what made the app appear to
    # freeze on startup. We short-circuit it with a fast static value
    # *before* customtkinter is imported, since we only use dark mode anyway.
    import platform
    platform.win32_ver = lambda *a, **kw: ("10", "", "", "")

import customtkinter as ctk
from deep_translator import GoogleTranslator


# ----------------------------------------------------------------------
#  Configuration
# ----------------------------------------------------------------------
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ACCENT = "#7C4DFF"          # violet accent used across the UI
ACCENT_HOVER = "#6939E0"
SURFACE = "#1E1F29"         # card background
BG = "#141520"              # window background
TEXT_MUTED = "#8A8D9F"

# A curated list of common languages -> ISO codes understood by
# deep-translator / Google Translate.
LANGUAGES = {
    "Auto Detect": "auto",
    "English": "en",
    "Urdu": "ur",
    "Arabic": "ar",
    "French": "fr",
    "Spanish": "es",
    "German": "de",
    "Chinese (Simplified)": "zh-CN",
    "Japanese": "ja",
    "Korean": "ko",
    "Russian": "ru",
    "Portuguese": "pt",
    "Italian": "it",
    "Turkish": "tr",
    "Hindi": "hi",
    "Bengali": "bn",
    "Persian": "fa",
    "Punjabi": "pa",
    "Dutch": "nl",
    "Greek": "el",
    "Vietnamese": "vi",
}

# Unicode ranges for languages that use a non-Latin script. Used to warn the
# user if their typed text doesn't match the script of the language they
# picked (e.g. typing Roman Urdu like "kya hal hai" while Source = Urdu).
# Languages not listed here (English, French, Spanish, etc.) use Latin
# script, so no check is needed for them.
SCRIPT_RANGES = {
    "Urdu": r"[\u0600-\u06FF\u0750-\u077F]",
    "Arabic": r"[\u0600-\u06FF\u0750-\u077F]",
    "Persian": r"[\u0600-\u06FF\u0750-\u077F]",
    "Chinese (Simplified)": r"[\u4E00-\u9FFF]",
    "Japanese": r"[\u3040-\u30FF\u4E00-\u9FFF]",
    "Korean": r"[\uAC00-\uD7A3]",
    "Russian": r"[\u0400-\u04FF]",
    "Hindi": r"[\u0900-\u097F]",
    "Bengali": r"[\u0980-\u09FF]",
    "Punjabi": r"[\u0A00-\u0A7F]",
    "Greek": r"[\u0370-\u03FF]",
}


def script_mismatch(language_name: str, text: str) -> bool:
    """
    Returns True if `text` looks like it does NOT match the expected script
    for `language_name` (e.g. Roman Urdu typed while Urdu is selected).
    Only checks languages present in SCRIPT_RANGES; everything else (Latin
    script languages, Auto Detect) is skipped.
    """
    pattern = SCRIPT_RANGES.get(language_name)
    if not pattern:
        return False

    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False

    matching = len(re.findall(pattern, text))
    # If less than 30% of alphabetic characters are in the expected script,
    # treat it as a likely mismatch (e.g. Roman Urdu typed as "Urdu").
    return (matching / len(letters)) < 0.3


class TranslatorApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("LinguaLoop — Language Translation Tool")
        self.geometry("980x640")
        self.minsize(860, 560)
        self.configure(fg_color=BG)

        self._build_header()
        self._build_language_bar()
        self._build_text_panels()
        self._build_action_bar()
        self._build_status_bar()

    # ------------------------------------------------------------------
    #  UI SECTIONS
    # ------------------------------------------------------------------
    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=30, pady=(24, 6))

        title = ctk.CTkLabel(
            header,
            text="LinguaLoop",
            font=ctk.CTkFont(family="Georgia", size=30, weight="bold"),
            text_color="white",
        )
        title.pack(side="left")

        subtitle = ctk.CTkLabel(
            header,
            text="  translate anything, instantly",
            font=ctk.CTkFont(size=14),
            text_color=TEXT_MUTED,
        )
        subtitle.pack(side="left", pady=(10, 0))

    def _build_language_bar(self):
        bar = ctk.CTkFrame(self, fg_color=SURFACE, corner_radius=16)
        bar.pack(fill="x", padx=30, pady=14)

        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=16)
        inner.grid_columnconfigure(0, weight=1)
        inner.grid_columnconfigure(1, weight=0)
        inner.grid_columnconfigure(2, weight=1)

        # Source language
        src_col = ctk.CTkFrame(inner, fg_color="transparent")
        src_col.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(src_col, text="FROM", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=TEXT_MUTED).pack(anchor="w")
        self.source_lang = ctk.CTkOptionMenu(
            src_col, values=list(LANGUAGES.keys()),
            fg_color="#262837", button_color=ACCENT, button_hover_color=ACCENT_HOVER,
            dropdown_fg_color="#262837", width=260, height=38,
            command=lambda _=None: self._update_script_hint(),
        )
        self.source_lang.set("Auto Detect")
        self.source_lang.pack(anchor="w", pady=(4, 0), fill="x")

        # Swap button
        swap_btn = ctk.CTkButton(
            inner, text="⇄", width=44, height=44, corner_radius=22,
            font=ctk.CTkFont(size=18, weight="bold"),
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            command=self._swap_languages,
        )
        swap_btn.grid(row=0, column=1, padx=16)

        # Target language
        tgt_col = ctk.CTkFrame(inner, fg_color="transparent")
        tgt_col.grid(row=0, column=2, sticky="ew")
        ctk.CTkLabel(tgt_col, text="TO", font=ctk.CTkFont(size=11, weight="bold"),
                     text_color=TEXT_MUTED).pack(anchor="w")
        self.target_lang = ctk.CTkOptionMenu(
            tgt_col, values=[l for l in LANGUAGES if l != "Auto Detect"],
            fg_color="#262837", button_color=ACCENT, button_hover_color=ACCENT_HOVER,
            dropdown_fg_color="#262837", width=260, height=38,
        )
        self.target_lang.set("Urdu")
        self.target_lang.pack(anchor="w", pady=(4, 0), fill="x")

    def _build_text_panels(self):
        panels = ctk.CTkFrame(self, fg_color="transparent")
        panels.pack(fill="both", expand=True, padx=30, pady=6)
        panels.grid_columnconfigure(0, weight=1)
        panels.grid_columnconfigure(1, weight=1)
        panels.grid_rowconfigure(0, weight=1)

        # --- Input panel ---
        input_card = ctk.CTkFrame(panels, fg_color=SURFACE, corner_radius=16)
        input_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))

        in_top = ctk.CTkFrame(input_card, fg_color="transparent")
        in_top.pack(fill="x", padx=16, pady=(14, 0))
        ctk.CTkLabel(in_top, text="Enter text", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="white").pack(side="left")
        self.char_count_label = ctk.CTkLabel(in_top, text="0 characters",
                                              font=ctk.CTkFont(size=11), text_color=TEXT_MUTED)
        self.char_count_label.pack(side="right")

        self.input_text = ctk.CTkTextbox(
            input_card, fg_color="#12131C", corner_radius=10,
            font=ctk.CTkFont(size=15), wrap="word", border_width=0,
        )
        self.input_text.pack(fill="both", expand=True, padx=16, pady=12)
        self.input_text.bind("<KeyRelease>", self._update_char_count)

        self.script_hint_label = ctk.CTkLabel(
            input_card, text="", font=ctk.CTkFont(size=11),
            text_color="#FFB74D", anchor="w", justify="left",
        )
        self.script_hint_label.pack(fill="x", padx=16, pady=(0, 4))

        clear_btn = ctk.CTkButton(
            input_card, text="Clear", width=90, height=30, corner_radius=8,
            fg_color="transparent", border_width=1, border_color=TEXT_MUTED,
            hover_color="#2A2C3A", text_color=TEXT_MUTED,
            command=self._clear_input,
        )
        clear_btn.pack(anchor="e", padx=16, pady=(0, 14))

        # --- Output panel ---
        output_card = ctk.CTkFrame(panels, fg_color=SURFACE, corner_radius=16)
        output_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        out_top = ctk.CTkFrame(output_card, fg_color="transparent")
        out_top.pack(fill="x", padx=16, pady=(14, 0))
        ctk.CTkLabel(out_top, text="Translation", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="white").pack(side="left")

        self.output_text = ctk.CTkTextbox(
            output_card, fg_color="#12131C", corner_radius=10,
            font=ctk.CTkFont(size=15), wrap="word", border_width=0,
        )
        self.output_text.pack(fill="both", expand=True, padx=16, pady=12)
        self.output_text.configure(state="disabled")

        out_actions = ctk.CTkFrame(output_card, fg_color="transparent")
        out_actions.pack(fill="x", padx=16, pady=(0, 14))

        self.copy_btn = ctk.CTkButton(
            out_actions, text="📋 Copy", width=100, height=32, corner_radius=8,
            fg_color="transparent", border_width=1, border_color=TEXT_MUTED,
            hover_color="#2A2C3A", text_color=TEXT_MUTED,
            command=self._copy_output,
        )
        self.copy_btn.pack(side="left")

    def _build_action_bar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=30, pady=(4, 4))

        self.translate_btn = ctk.CTkButton(
            bar, text="Translate", width=200, height=46, corner_radius=12,
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            command=self._start_translation,
        )
        self.translate_btn.pack()

    def _build_status_bar(self):
        self.status_label = ctk.CTkLabel(
            self, text="Ready", font=ctk.CTkFont(size=11), text_color=TEXT_MUTED
        )
        self.status_label.pack(pady=(0, 12))

    # ------------------------------------------------------------------
    #  ACTIONS
    # ------------------------------------------------------------------
    def _update_char_count(self, event=None):
        text = self.input_text.get("1.0", "end-1c")
        self.char_count_label.configure(text=f"{len(text)} characters")
        self._update_script_hint(text)

    def _update_script_hint(self, text=None):
        if text is None:
            text = self.input_text.get("1.0", "end-1c")
        src = self.source_lang.get()
        if text.strip() and script_mismatch(src, text):
            self.script_hint_label.configure(
                text=f"⚠ This doesn't look like {src} script — type in {src}'s "
                     f"own alphabet for an accurate translation."
            )
        else:
            self.script_hint_label.configure(text="")

    def _clear_input(self):
        self.input_text.delete("1.0", "end")
        self._set_output("")
        self._update_char_count()
        self.script_hint_label.configure(text="")

    def _swap_languages(self):
        src = self.source_lang.get()
        tgt = self.target_lang.get()
        if src == "Auto Detect":
            messagebox.showinfo("Can't swap", "Pick a specific source language before swapping.")
            return
        self.source_lang.set(tgt)
        self.target_lang.set(src)

    def _set_output(self, text):
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", "end")
        self.output_text.insert("1.0", text)
        self.output_text.configure(state="disabled")

    def _start_translation(self):
        text = self.input_text.get("1.0", "end-1c").strip()
        if not text:
            messagebox.showwarning("Nothing to translate", "Please type or paste some text first.")
            return

        src = self.source_lang.get()
        if script_mismatch(src, text):
            proceed = messagebox.askyesno(
                "Script mismatch",
                f"Your text doesn't look like it's written in {src} script.\n\n"
                f"If you meant Roman/English letters, switch 'FROM' to English "
                f"instead — otherwise the translation may come out wrong.\n\n"
                "Translate anyway?",
            )
            if not proceed:
                return

        self.translate_btn.configure(state="disabled", text="Translating...")
        self.status_label.configure(text="Contacting translation service…")

        thread = threading.Thread(target=self._run_translation, args=(text,), daemon=True)
        thread.start()

    def _run_translation(self, text):
        src_code = LANGUAGES[self.source_lang.get()]
        tgt_code = LANGUAGES[self.target_lang.get()]
        try:
            result = GoogleTranslator(source=src_code, target=tgt_code).translate(text)
            self.after(0, self._on_translation_success, result)
        except Exception as exc:
            self.after(0, self._on_translation_error, str(exc))

    def _on_translation_success(self, result):
        self._set_output(result)
        self.translate_btn.configure(state="normal", text="Translate")
        self.status_label.configure(text="Done ✓")

    def _on_translation_error(self, error_msg):
        self.translate_btn.configure(state="normal", text="Translate")
        self.status_label.configure(text="Translation failed")
        messagebox.showerror(
            "Translation error",
            f"Could not translate the text.\n\nDetails: {error_msg}\n\n"
            "Check your internet connection and try again.",
        )

    def _copy_output(self):
        text = self.output_text.get("1.0", "end-1c")
        if not text.strip():
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_label.configure(text="Copied to clipboard ✓")


if __name__ == "__main__":
    app = TranslatorApp()
    app.mainloop()