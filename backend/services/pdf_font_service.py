"""
Centralized Unicode TrueType Font Registration & Text Normalization for AETHERIS PDFs.

Packages licensed DejaVu Sans fonts (regular, bold, italic, bold-italic) inside
`backend/assets/fonts/` so PDF generation works identically across Windows, Linux,
and Vercel serverless deployments without relying on OS-installed fonts.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import unicodedata
from typing import Any, FrozenSet, Tuple
from xml.sax.saxutils import escape

import reportlab
from reportlab import rl_config
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont

logger = logging.getLogger("Aetheris.PDFFontService")

PDF_RENDERER_VERSION = "unicode_ttf_v2"

FONT_REGULAR = "AetherisSans"
FONT_BOLD = "AetherisSans-Bold"
FONT_ITALIC = "AetherisSans-Italic"
FONT_BOLD_ITALIC = "AetherisSans-BoldItalic"

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_PACKAGED_FONTS_DIR = os.path.join(_BACKEND_DIR, "assets", "fonts")
_REPORTLAB_FONTS_DIR = os.path.join(os.path.dirname(reportlab.__file__), "fonts")

_FONT_LOCK = threading.Lock()
_REGISTERED = False
_ACTIVE_FONT_SOURCE = ""
_SUPPORTED_CODEPOINTS: FrozenSet[int] = frozenset()

# Internal XML prompt markers accidentally echoed by LLMs (strip tags only, keep user text)
_INTERNAL_PROMPT_TAG_RE = re.compile(
    r"</?(?:USER_PARAMETERS|PROJECT_CONTEXT|VERIFIED_MONGODB_METRICS|"
    r"VERIFIED_MONGODB_RECORDS|SECTION_REGENERATION_REQUEST|"
    r"SCENARIO|EXISTING_RISK|PREFERENCES)\s*>|\[ESCAPED_TAG\]|\[ESCAPED\]",
    flags=re.IGNORECASE,
)

# Normalize problematic hyphens, invisible controls, special spaces, and smart quotes
_CHAR_NORMALIZATION_MAP = {
    # Non-breaking / exotic hyphens & dashes that show as boxes in legacy fonts or cause awkward breaks
    "\u2010": "-",  # HYPHEN
    "\u2011": "-",  # NON-BREAKING HYPHEN (commonly emitted by gpt-oss-120b: web‑based, 12‑week)
    "\u2012": "-",  # FIGURE DASH
    "\u2015": "-",  # HORIZONTAL BAR
    "\ufe58": "-",  # SMALL EM DASH
    "\ufe63": "-",  # SMALL HYPHEN-MINUS
    "\uff0d": "-",  # FULLWIDTH HYPHEN-MINUS
    # Invisible / zero-width / soft-hyphen control characters
    "\u00ad": "",   # SOFT HYPHEN
    "\u200b": "",   # ZERO WIDTH SPACE
    "\u200c": "",   # ZERO WIDTH NON-JOINER
    "\u200d": "",   # ZERO WIDTH JOINER
    "\u200e": "",   # LEFT-TO-RIGHT MARK
    "\u200f": "",   # RIGHT-TO-LEFT MARK
    "\u2060": "",   # WORD JOINER
    "\ufeff": "",   # BOM / ZERO WIDTH NO-BREAK SPACE
    "\ufffc": "",   # OBJECT REPLACEMENT CHARACTER
    # Non-standard whitespace
    "\u00a0": " ",  # NO-BREAK SPACE
    "\u1680": " ",
    "\u2000": " ",
    "\u2001": " ",
    "\u2002": " ",
    "\u2003": " ",
    "\u2004": " ",
    "\u2005": " ",
    "\u2006": " ",
    "\u2007": " ",
    "\u2008": " ",
    "\u2009": " ",  # THIN SPACE
    "\u200a": " ",  # HAIR SPACE
    "\u202f": " ",  # NARROW NO-BREAK SPACE
    "\u205f": " ",  # MEDIUM MATHEMATICAL SPACE
    "\u3000": " ",  # IDEOGRAPHIC SPACE
    # Smart quotation marks -> clean printable ASCII quotes
    "\u2018": "'",
    "\u2019": "'",
    "\u201a": "'",
    "\u201b": "'",
    "\u2032": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u201e": '"',
    "\u201f": '"',
    "\u2033": '"',
    "\u2024": ".",
}

_FALLBACK_SYMBOL_REPLACEMENTS = {
    "\u2013": "-",     # en dash
    "\u2014": "--",    # em dash
    "\u2022": "*",     # bullet
    "\u2023": "*",     # triangular bullet
    "\u25aa": "*",     # small black square bullet
    "\u25cf": "*",     # black circle
    "\u2192": "->",    # right arrow
    "\u2190": "<-",    # left arrow
    "\u2194": "<->",   # bidirectional arrow
    "\u2212": "-",     # minus sign
    "\u2264": "<=",    # <=
    "\u2265": ">=",    # >=
    "\u2260": "!=",    # !=
    "\u2248": "~=",    # approx
    "\u00d7": "x",     # multiplication
    "\u00f7": "/",     # division
    "\u00b1": "+/-",   # plus-minus
    "\u2713": "[OK]",  # check mark
    "\u2714": "[OK]",
    "\u2715": "[X]",
    "\u2717": "[X]",
    "\u2718": "[X]",
    "\u2026": "...",   # ellipsis
}


def _resolve_font_paths() -> Tuple[str, str, str, str, str]:
    dejavu_candidates = (
        os.path.join(_PACKAGED_FONTS_DIR, "DejaVuSans.ttf"),
        os.path.join(_PACKAGED_FONTS_DIR, "DejaVuSans-Bold.ttf"),
        os.path.join(_PACKAGED_FONTS_DIR, "DejaVuSans-Oblique.ttf"),
        os.path.join(_PACKAGED_FONTS_DIR, "DejaVuSans-BoldOblique.ttf"),
    )
    if all(os.path.isfile(p) for p in dejavu_candidates):
        return (*dejavu_candidates, "DejaVuSans")

    vera_candidates = (
        os.path.join(_REPORTLAB_FONTS_DIR, "Vera.ttf"),
        os.path.join(_REPORTLAB_FONTS_DIR, "VeraBd.ttf"),
        os.path.join(_REPORTLAB_FONTS_DIR, "VeraIt.ttf"),
        os.path.join(_REPORTLAB_FONTS_DIR, "VeraBI.ttf"),
    )
    if all(os.path.isfile(p) for p in vera_candidates):
        logger.warning(
            "Packaged DejaVu Sans fonts not found at %s; falling back to ReportLab Bitstream Vera.",
            _PACKAGED_FONTS_DIR,
        )
        return (*vera_candidates, "BitstreamVeraSans")

    raise FileNotFoundError(
        f"Unicode PDF TrueType fonts not found in {_PACKAGED_FONTS_DIR} or {_REPORTLAB_FONTS_DIR}."
    )


def register_aetheris_fonts() -> Tuple[str, str, str, str]:
    """
    Idempotently registers `AetherisSans` (Regular/Bold/Italic/BoldItalic) TTFonts
    and font family mapping so ReportLab never falls back to Helvetica.
    """
    global _REGISTERED, _ACTIVE_FONT_SOURCE, _SUPPORTED_CODEPOINTS

    if _REGISTERED and FONT_REGULAR in pdfmetrics.getRegisteredFontNames():
        return FONT_REGULAR, FONT_BOLD, FONT_ITALIC, FONT_BOLD_ITALIC

    with _FONT_LOCK:
        if _REGISTERED and FONT_REGULAR in pdfmetrics.getRegisteredFontNames():
            return FONT_REGULAR, FONT_BOLD, FONT_ITALIC, FONT_BOLD_ITALIC

        reg_path, bold_path, ital_path, bi_path, label = _resolve_font_paths()

        reg_font = TTFont(FONT_REGULAR, reg_path)
        bold_font = TTFont(FONT_BOLD, bold_path)
        ital_font = TTFont(FONT_ITALIC, ital_path)
        bi_font = TTFont(FONT_BOLD_ITALIC, bi_path)

        pdfmetrics.registerFont(reg_font)
        pdfmetrics.registerFont(bold_font)
        pdfmetrics.registerFont(ital_font)
        pdfmetrics.registerFont(bi_font)
        registerFontFamily(
            FONT_REGULAR,
            normal=FONT_REGULAR,
            bold=FONT_BOLD,
            italic=FONT_ITALIC,
            boldItalic=FONT_BOLD_ITALIC,
        )

        # Intersection ensures glyphs used in bold/italic spans also exist cleanly
        cmap_reg = set(reg_font.face.charToGlyph.keys())
        cmap_bold = set(bold_font.face.charToGlyph.keys())
        cmap_ital = set(ital_font.face.charToGlyph.keys())
        _SUPPORTED_CODEPOINTS = frozenset(cmap_reg & cmap_bold & cmap_ital)
        _ACTIVE_FONT_SOURCE = label
        rl_config.canvas_basefontname = FONT_REGULAR
        _REGISTERED = True
        logger.info("Registered PDF Unicode TTFont family '%s' (%s glyphs).", label, len(_SUPPORTED_CODEPOINTS))

    return FONT_REGULAR, FONT_BOLD, FONT_ITALIC, FONT_BOLD_ITALIC


def get_active_font_source() -> str:
    register_aetheris_fonts()
    return _ACTIVE_FONT_SOURCE


def get_supported_codepoints() -> FrozenSet[int]:
    register_aetheris_fonts()
    return _SUPPORTED_CODEPOINTS


def strip_internal_prompt_markers(text: str) -> str:
    """
    Removes accidental internal XML prompt delimiters (e.g. `<USER_PARAMETERS>`)
    without discarding meaningful user-provided or academic text inside them.
    """
    if not text:
        return ""
    cleaned = _INTERNAL_PROMPT_TAG_RE.sub("", text)
    # Collapse excess spaces introduced around removed inline tags without eating newlines
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def normalize_pdf_text(text: Any) -> str:
    """
    Normalizes unsupported Unicode characters (non-breaking hyphens, special spaces,
    smart quotes, invisible control chars) and strips internal prompt markers while
    preserving meaningful punctuation and mathematical symbols supported by DejaVu Sans.
    """
    supported = get_supported_codepoints()
    s = strip_internal_prompt_markers(str(text if text is not None else ""))

    for src, dst in _CHAR_NORMALIZATION_MAP.items():
        if src in s:
            s = s.replace(src, dst)

    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "  ")

    out_chars = []
    for ch in s:
        if ch == "\n":
            out_chars.append("\n")
            continue
        code = ord(ch)
        if code < 32 or code == 127:
            continue
        if ch == "\ufffd":  # replacement character 
            continue
        if not supported or code in supported:
            out_chars.append(ch)
            continue
        if ch in _FALLBACK_SYMBOL_REPLACEMENTS:
            out_chars.append(_FALLBACK_SYMBOL_REPLACEMENTS[ch])
            continue
        # Attempt compatibility decomposition (e.g., ligatures / stylized digits)
        decomposed = unicodedata.normalize("NFKD", ch)
        filtered = "".join(
            c for c in decomposed if ord(c) >= 32 and (not supported or ord(c) in supported)
        )
        if filtered:
            out_chars.append(filtered)

    return "".join(out_chars)


def escape_pdf_paragraph_text(text: Any) -> str:
    """Normalizes Unicode safely and escapes XML entities for ReportLab Paragraphs."""
    return escape(normalize_pdf_text(text)).replace("\n", "<br/>")
