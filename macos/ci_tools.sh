#!/bin/bash
# The tools the tests use on a Mac in CI, which are Homebrew's (DECISIONS §530).
#
#     macos/ci_tools.sh key        the name they are kept under: this runner's image and the week
#     macos/ci_tools.sh install    unpacks what a run before kept, or has Homebrew install it, and
#                                  packs that for the runs after it
#
# Homebrew pours their 68 packages one after the other, which takes three minutes of each
# job; the files it left there are unpacked in seconds on another runner of the same image.
set -euo pipefail
WANT="ffmpeg-full xorriso libdvdnav libbluray dvdauthor cdrtools luajit"
KEPT="${KEPT:-$HOME/oncemore-tools}"

case "${1:-}" in
  key)
    echo "tools-$(uname -m)-${ImageOS:-}-${ImageVersion:-}-$(date -u +%G-%V)-$(shasum -a 256 "$0" | cut -c1-12)"
    ;;
  install)
    brew="$(brew --prefix)"
    if [ -f "$KEPT/tools.tar" ]; then
      # (what the runner has already, as links of its own, is left as it is: tar says so and goes on)
      tar -xf "$KEPT/tools.tar" -C "$brew" 2> /dev/null || echo "not all of what was kept was unpacked"
      if "$brew/opt/ffmpeg-full/bin/ffmpeg" -hide_banner -version > /dev/null &&
          "$brew/bin/xorriso" -version > /dev/null 2>&1 &&
          "$brew/bin/mkisofs" -version > /dev/null 2>&1 &&
          "$brew/bin/luajit" -v > /dev/null 2>&1 &&
          [ -e "$brew/opt/libdvdnav/lib" ] && [ -e "$brew/opt/libbluray/lib" ]; then
        exit 0
      fi
      echo "what was kept does not run here: installed anew"
    fi
    mkdir -p "$KEPT"
    touch "$KEPT/before"
    sleep 1                        # (a file made in the same second is not newer)
    brew install $WANT
    # what is new under Homebrew's folder, without what is Homebrew itself
    (cd "$brew" && find . \( -path ./Library -o -path ./.git -o -path ./var/homebrew/locks \) -prune \
      -o \( -type f -o -type l \) -cnewer "$KEPT/before" -print) > "$KEPT/list"
    tar -cf "$KEPT/tools.tar" -C "$brew" -T "$KEPT/list"
    rm -f "$KEPT/before" "$KEPT/list"
    ls -l "$KEPT/tools.tar"
    ;;
  *)
    sed -n '2,11s/^# \{0,1\}//p' "$0"
    exit 2
    ;;
esac
