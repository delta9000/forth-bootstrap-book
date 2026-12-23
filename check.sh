#!/usr/bin/env bash
# Check the book against its pin, or a proposed FORTH_BOOTSTRAP checkout.
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# -gt 1 || ( $# -eq 1 && $1 != --static ) ]]; then
    echo "usage: $0 [--static]" >&2
    exit 2
fi
src=${FORTH_BOOTSTRAP:-forth-bootstrap}
if [[ ! -x "$src/seed/build.sh" ]]; then
    echo "check: initialize the forth-bootstrap submodule or set FORTH_BOOTSTRAP" >&2
    exit 1
fi
if [[ -z ${FORTH_BOOTSTRAP:-} ]]; then
    pin=$(git rev-parse :forth-bootstrap)
    checkout=$(git -C "$src" rev-parse HEAD)
    if [[ $checkout != "$pin" ]]; then
        echo "check: forth-bootstrap is at $checkout, expected the indexed pin $pin" >&2
        exit 1
    fi
    if ! git -C "$src" diff --quiet HEAD --; then
        echo "check: tracked bootstrap files differ from the pin. Use FORTH_BOOTSTRAP for edits." >&2
        exit 1
    fi
fi
command -v node >/dev/null || { echo "check: Node.js required" >&2; exit 1; }
python3 -m unittest discover -s tools/tests
if [[ $# -eq 0 ]]; then
    tools/tangle.sh verify --strict --assemble
else
    tools/tangle.sh verify --strict
fi
python3 tools/check-links.py
if [[ $# -eq 0 ]]; then
    (
        cd "$src"
        ./seed/build.sh
        sha256sum -c tests/pins/seed.sha256
        python3 tests/seed/asm-check.py
        python3 tests/forth/asm-check.py
        python3 tests/cc/asm-check.py
    )
fi
python3 tools/check-tryit.py "$@"
