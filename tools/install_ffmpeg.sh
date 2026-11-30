#!/usr/bin/env bash
# Installs ffmpeg (with the libmp3lame encoder the episodes need) on the GitHub runner. Used by render.yml (b395, 30 Nov 2026).
#
#   bash tools/install_ffmpeg.sh <cache-hit>     (cache-hit: "true" when ~/apt-ffmpeg came back from this runner image's cache)
#
# Order: ffmpeg already on the runner; else the packages kept by an earlier run on the same runner image (a few seconds);
# else Ubuntu's servers (once took 35 minutes, 27 Oct), and then it writes save=true to $GITHUB_OUTPUT so the workflow
# keeps them for the next run on this image.
#
# Why (b395): until 30 Nov the cached packages were put in with `dpkg -i` and one cache served every runner image. When
# GitHub's image 20261122 arrived they no longer fitted: `dpkg -i` failed (silently) and left half-installed packages,
# so the fallback `apt-get install -f ffmpeg` stopped with "Unmet dependencies" (exit 100) on every run from Sat 28 Nov.
# Now the cache is kept per runner image (render.yml), the cached packages go in through apt, which checks the whole set
# before it changes anything and refuses to remove or downgrade (a set that doesn't fit stops cleanly: tested on
# GitHub's runner, 30 Nov), and the fallback mends anything half-installed before it fetches from Ubuntu.
# (Not --no-download: with it apt refused even a complete set kept on the same image, "Unable to fetch some archives".)
#
# No pipefail on purpose: `ffmpeg ... | grep` must not fail when ffmpeg is cut off after grep has its answer.
set -eu

cache_hit="${1:-false}"
log=/tmp/ffmpeg-cache.log
debs=("$HOME"/apt-ffmpeg/*.deb)

has_ffmpeg() {
  command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null \
    && ffmpeg -hide_banner -encoders 2>/dev/null | grep libmp3lame >/dev/null
}

# shellcheck disable=SC2024  # the log is the runner user's own file in /tmp; only apt runs as root
if has_ffmpeg; then
  echo "ffmpeg already on the runner"
elif [ "$cache_hit" = "true" ] && [ -e "${debs[0]}" ] \
     && sudo apt-get install -y -qq --no-remove "${debs[@]}" >"$log" 2>&1 \
     && has_ffmpeg; then
  echo "ffmpeg from the cache (${#debs[@]} packages)"
else
  if [ -s "$log" ]; then
    echo "the cached ffmpeg packages don't fit this runner, so they come from Ubuntu instead; apt said:"
    tail -n 8 "$log"
  fi
  sudo dpkg --configure -a || true        # mends anything left half-installed (as dpkg -i used to leave)
  sudo apt-get clean                      # so that only what this install downloads is kept below
  sudo apt-get update -qq
  sudo apt-get install -y -qq -f          # the same, for packages whose dependencies are missing
  sudo apt-get install -y -qq ffmpeg
  # keep exactly this runner's set: a set mixed with packages that didn't fit can't be put in again (test, 30 Nov)
  rm -rf "$HOME/apt-ffmpeg"
  mkdir -p "$HOME/apt-ffmpeg"
  cp /var/cache/apt/archives/*.deb "$HOME/apt-ffmpeg/" 2>/dev/null || true
  if ls "$HOME"/apt-ffmpeg/*.deb >/dev/null 2>&1; then
    echo "save=true" >> "${GITHUB_OUTPUT:-/dev/null}"
  fi
  echo "ffmpeg from Ubuntu's servers"
fi

if ! has_ffmpeg; then
  echo "::error::ffmpeg with the libmp3lame encoder (which the episodes need) is not installed"
  exit 1
fi
ffmpeg -hide_banner -version 2>/dev/null | sed -n 1p
