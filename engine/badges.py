"""Deterministic shields-style SVG Integrity Badge generator."""

from __future__ import annotations

from xml.sax.saxutils import escape

TIER_COLORS: dict[str, str] = {
    "S": "#059669",
    "A": "#0D9488",
    "B": "#2563EB",
    "C": "#D97706",
    "D": "#DC2626",
}

_LEFT_BG = "#0F172A"
_LEFT_LABEL = "MedBench Audit"

_CHAR_WIDTHS: dict[str, float] = {
    "i": 3.5,
    "l": 3.5,
    "I": 4.2,
    "j": 4.0,
    "f": 4.2,
    "t": 4.5,
    "r": 4.8,
    " ": 4.0,
    ".": 3.8,
    "·": 4.5,
    "-": 4.5,
    "m": 9.8,
    "w": 9.0,
    "M": 9.5,
    "W": 10.2,
}


def _estimate_text_width(text: str) -> int:
    total = 0.0
    for ch in text:
        if ch in _CHAR_WIDTHS:
            total += _CHAR_WIDTHS[ch]
        elif ch.isupper():
            total += 7.6
        elif ch.isdigit():
            total += 6.8
        else:
            total += 6.4
    return int(round(total)) + 12


def render_badge(slug: str, score: float, tier: str, flags: list[str] | None = None) -> str:
    """Render a deterministic flat shields-style SVG badge (height 20px)."""
    right_label = f"{score:.1f} · Tier {tier}"
    right_bg = TIER_COLORS.get(tier, "#475569")

    left_w = _estimate_text_width(_LEFT_LABEL)
    right_w = _estimate_text_width(right_label)
    total_w = left_w + right_w

    left_x = left_w * 5
    right_x = (left_w + right_w / 2) * 10
    left_len = (left_w - 10) * 10
    right_len = (right_w - 10) * 10

    flag_note = f" ({', '.join(flags)})" if flags else ""
    aria = escape(f"{_LEFT_LABEL} {slug}: {right_label}{flag_note}")
    left_esc = escape(_LEFT_LABEL)
    right_esc = escape(right_label)

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="20" '
        f'role="img" aria-label="{aria}">\n'
        f"  <title>{aria}</title>\n"
        f'  <linearGradient id="s" x2="0" y2="100%">\n'
        f'    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>\n'
        f'    <stop offset="1" stop-opacity=".1"/>\n'
        f"  </linearGradient>\n"
        f'  <clipPath id="r">\n'
        f'    <rect width="{total_w}" height="20" rx="3" fill="#fff"/>\n'
        f"  </clipPath>\n"
        f'  <g clip-path="url(#r)">\n'
        f'    <rect width="{left_w}" height="20" fill="{_LEFT_BG}"/>\n'
        f'    <rect x="{left_w}" width="{right_w}" height="20" fill="{right_bg}"/>\n'
        f'    <rect width="{total_w}" height="20" fill="url(#s)"/>\n'
        f"  </g>\n"
        f'  <g fill="#fff" text-anchor="middle" '
        f'font-family="Verdana,Geneva,DejaVu Sans,sans-serif" '
        f'text-rendering="geometricPrecision" font-size="110">\n'
        f'    <text aria-hidden="true" x="{left_x}" y="150" fill="#010101" '
        f'fill-opacity=".3" transform="scale(.1)" textLength="{left_len}">{left_esc}</text>\n'
        f'    <text x="{left_x}" y="140" transform="scale(.1)" '
        f'fill="#fff" textLength="{left_len}">{left_esc}</text>\n'
        f'    <text aria-hidden="true" x="{int(round(right_x))}" y="150" fill="#010101" '
        f'fill-opacity=".3" transform="scale(.1)" textLength="{right_len}">{right_esc}</text>\n'
        f'    <text x="{int(round(right_x))}" y="140" transform="scale(.1)" '
        f'fill="#fff" textLength="{right_len}">{right_esc}</text>\n'
        f"  </g>\n"
        f"</svg>\n"
    )
