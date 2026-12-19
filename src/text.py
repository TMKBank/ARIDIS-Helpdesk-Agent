"""Normalize Vietnamese text for matching."""

from unicodedata import combining, normalize


def fold_vietnamese(value: str) -> str:
    return "".join(char for char in normalize("NFD", value.lower()) if not combining(char)).replace("đ", "d")
