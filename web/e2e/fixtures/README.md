Three PDFs for `uploads.spec.js`, made with reportlab and DejaVu Sans (which has Hebrew):

- `notes.pdf` — six lines of Hebrew stored in visual order, the way Word and browsers write them
  (each line already flipped for the page). pdf.js reads it back in reading order. One line contains the
  marker `מילת-בדיקה-ייחודית`.
- `reversed.pdf` — the same lines stored in reading order, which pdf.js flips the wrong way: every line comes out
  backwards. The upload is refused with a reason instead of teaching from it.
- `scanned.pdf` — a page with a rectangle and no text at all.

To make them again: register DejaVuSans.ttf and `drawString` each line (`line[::-1]` for `notes.pdf`),
and for the third draw only `rect(...)`.
