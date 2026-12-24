# Source from forth-bootstrap/ in Bash. No build runs during setup.
work=$(mktemp -d) || return 1
mine="$HOME/forth-notes/cc.fth"

build() (
  set -eu
  : > "$work/out" || exit $?
  job=$mine
  if (( $# )); then
    job="$work/lesson.fth"
    python3 ../tools/steps.py "$1" > "$job" || exit $?
  fi
  python3 boot/lesson.py build "$job" -o "$work/out"
)
