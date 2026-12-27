#!/usr/bin/env bash
# Downloads Pyodide (the Python-in-WebAssembly runtime) once, at build time,
# and unpacks it into web/public/pyodide so Vite serves it from our own
# origin. The student's browser then never talks to a CDN to run Python —
# only to us, which is why this isn't fetched at request time.
set -euo pipefail

VERSION="0.27.2"
URL="https://github.com/pyodide/pyodide/releases/download/${VERSION}/pyodide-core-${VERSION}.tar.bz2"
SHA256="0ca72c466059d9b9c1b974a60586dd07f7b861088087fed0e03f898f737d566f"

cd "$(dirname "$0")/.."
DEST="web/public/pyodide"
if [ -f "$DEST/pyodide.js" ]; then
  echo "pyodide already present in $DEST, skipping download"
  exit 0
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -sSL -o "$TMP/pyodide-core.tar.bz2" "$URL"
echo "${SHA256}  ${TMP}/pyodide-core.tar.bz2" | sha256sum -c -

mkdir -p "$DEST"
tar xjf "$TMP/pyodide-core.tar.bz2" -C "$TMP"
mv "$TMP/pyodide"/* "$DEST/"
echo "pyodide ${VERSION} unpacked into $DEST"
