"""Explicit, overlapping G10 FX pair taxonomy for research specialization.

This is a classification aid, not a correlation model or trading signal. Unknown
and non-standard instruments receive no inferred family labels; callers may add
their own reviewed labels through the explicit pair_families field.
"""
from __future__ import annotations

import re

G10_CURRENCIES = frozenset({"AUD", "CAD", "CHF", "EUR", "GBP", "JPY", "NOK", "NZD", "SEK", "USD"})
G10_MAJOR_PAIRS = frozenset({
    "AUDUSD", "EURUSD", "GBPUSD", "NZDUSD",
    "USDCAD", "USDCHF", "USDJPY",
})


def classify_currency_pair(symbol: str) -> list[str]:
    """Return transparent overlapping taxonomy labels for a standard six-letter FX pair."""
    if not isinstance(symbol, str):
        return []
    normalized = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z]{6}", normalized):
        return []
    base, quote = normalized[:3], normalized[3:]
    if base == quote:
        return []

    labels: set[str] = set()
    if base == "USD":
        labels.add("USD_BASE")
    if quote == "USD":
        labels.add("USD_QUOTE")
    if base in G10_CURRENCIES and quote in G10_CURRENCIES:
        labels.add("G10_MAJOR" if normalized in G10_MAJOR_PAIRS else "G10_CROSS")
    if "EUR" in (base, quote):
        labels.add("EUR_PAIR")
    if "GBP" in (base, quote):
        labels.add("GBP_PAIR")
    if "JPY" in (base, quote):
        labels.add("JPY_PAIR")
    if {"AUD", "NZD", "CAD"}.intersection((base, quote)):
        labels.add("COMMODITY_CURRENCY_PAIR")
    if {"EUR", "GBP", "CHF", "NOK", "SEK"}.intersection((base, quote)):
        labels.add("EUROPEAN_CURRENCY_PAIR")
    return sorted(labels)
