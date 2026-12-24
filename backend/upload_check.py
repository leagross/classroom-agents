"""Is this upload really text? Decided from what is inside it, not from its name.

A file called notes.txt can be a PDF, a zip or a program. Such a file decoded
as text becomes noise that would be sent to the model (and paid for) as if it
were the student's material, so it is refused with a message naming the file.

The browser runs the same rules on the raw bytes to answer at once
(web/src/lib/uploads.js); this copy is the one that counts, since a request
can come from anywhere.
"""

# What a file of each binary kind starts with, once decoded as text.
SIGNATURES = {
    "%PDF-": "PDF",
    "PK\x03\x04": "ZIP (או מסמך Office)",
    "\x7fELF": "תוכנה",
    "MZ": "תוכנה",
    "\x89PNG": "תמונה",
    "GIF8": "תמונה",
    "\xff\xd8\xff": "תמונה",
    "\x1f\x8b": "קובץ דחוס",
    "\xd0\xcf\x11\xe0": "מסמך Office ישן",
}
MAX_BAD_RATIO = 0.02  # replacement characters and control characters, out of all characters


class NotTextError(ValueError):
    pass


def problem_with(text: str) -> str | None:
    """None when it looks like text; otherwise what is wrong, in Hebrew."""
    head = text[:8]
    for sig, kind in SIGNATURES.items():
        if head.startswith(sig):
            return f"זה קובץ {kind}, לא טקסט"
    if "\x00" in text:
        return "הקובץ מכיל תווים בינאריים"
    bad = sum(1 for c in text if c == "\ufffd" or (c < " " and c not in "\n\r\t"))
    if bad / max(len(text), 1) > MAX_BAD_RATIO:
        return "התוכן לא נקרא כטקסט תקין (קידוד לא מוכר, או קובץ שאינו טקסט)"
    return None


def require_text(title: str, text: str) -> None:
    problem = problem_with(text)
    if problem:
        raise NotTextError(f"{title}: {problem}")
