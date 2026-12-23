# Source from forth-bootstrap/ in Bash. No build runs during setup.
work=$(mktemp -d) || return 1
runner=()
mine="$HOME/forth-notes/cc.fth"

build() (
  set -eu
  : > "$work/out" || exit $?
  job=$mine
  if (( $# )); then
    job="$work/lesson.fth"
    python3 ../tools/steps.py "$1" > "$job" || exit $?
  fi
  "${runner[@]}" ./seed-forth forth/010-lib.fth \
    "$job" > "$work/out" || exit $?
  if ! printf '\177ELF' | cmp -s -n 4 - "$work/out"; then
    echo "Expected an ELF file in $work/out" >&2
    exit 1
  fi
  wc -c < "$work/out"
  chmod +x "$work/out" || exit $?
  status=0
  "${runner[@]}" "$work/out" || status=$?
  printf 'exit %s\n' "$status"
)
