#!/bin/sh
# The slideshows and joined clips on the ffmpeg of Debian 13, 7.1 (DECISIONS
# §537), in its container, the repository at the current folder:
#   docker run --rm -v "$PWD:/w:ro" -w /w debian:13 sh tools/on_debian.sh
set -e
export PYTHONDONTWRITEBYTECODE=1 DEBIAN_FRONTEND=noninteractive
again() { for i in 1 2 3; do timeout -k 10 200 "$@" && return; dpkg --configure -a; done; return 1; }
again apt-get update -qq
again apt-get install -y -qq --no-install-recommends ffmpeg python3 fonts-dejavu-core fonts-noto-cjk >/dev/null
ffmpeg -version | head -1
python3 -m unittest tests.test_review_537 tests.test_slideshow tests.test_longshow \
  tests.test_video_fixed.TestClipFadeEncoded tests.test_gui.TestGuiApi.test_clips_join \
  tests.test_gui.TestGuiApi.test_slideshow_render tests.test_source_formats.TestDvd
