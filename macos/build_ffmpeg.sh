#!/bin/bash
# Build the ffmpeg and ffprobe that Oncemore.app carries, so the app needs
# nothing installed beside it (DECISIONS §130, §504).
#
#   macos/build_ffmpeg.sh <out-dir>
#
# Static programs from pinned, checksum-verified sources: FFmpeg with x264
# (H.264 for Blu-ray and the web version), x265 (HEVC for a 4K Blu-ray; its
# 10-bit build alone, as that is all such a disc takes), zimg (zscale: HDR to
# ordinary colours and back) and FreeType + HarfBuzz (drawtext, the menu
# text). Everything else FFmpeg needs is in FFmpeg itself or in macOS (zlib,
# bzip2, iconv, the C++ library and VideoToolbox, the Mac's own encoders);
# nothing is linked from Homebrew. With x264 and x265 the programs are GPL,
# which fits oncemore's GPL-3.0; the sources are copied to <out-dir>/sources
# so a release can carry them.
#
# <out-dir> gets ffmpeg, ffprobe, licenses/, sources/ and README.txt.
# Built once per architecture and kept in FFMPEG_CACHE (default
# dist/.cache/ffmpeg); a change to this script builds again. CI's cache has
# this file's hash in its key, so it does too.
#
# Needs: a C and C++ compiler, make, pkg-config, meson + ninja (HarfBuzz),
# cmake (x265), autoconf + automake + libtool (zimg, whose archive has no
# configure yet), and nasm on Intel. Runs on Linux too (to try the
# configuration), where it makes Linux programs, without VideoToolbox.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUTDIR="${1:?usage: build_ffmpeg.sh <out-dir>}"
ARCH="${ARCH:-$(uname -m)}"
CACHE="${FFMPEG_CACHE:-$ROOT/dist/.cache/ffmpeg}"
JOBS="$(sysctl -n hw.ncpu 2>/dev/null || nproc)"

FFMPEG_VERSION=9.0.2
X264_COMMIT=b35605ace3ddf7c1a5d67a2eb553f034aef41d55   # the stable branch, 2025-06-08
X265_VERSION=4.2
ZIMG_VERSION=3.0.6
FREETYPE_VERSION=2.15.0
HARFBUZZ_VERSION=14.6.0

# file  sha256  url
SOURCES="
ffmpeg-$FFMPEG_VERSION.tar.xz 8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VERSION.tar.xz
x264-$X264_COMMIT.tar.bz2 6eeb82934e69fd51e043bd8c5b0d152839638d1ce7aa4eea65a3fedcf83ff224 https://code.videolan.org/videolan/x264/-/archive/$X264_COMMIT/x264-$X264_COMMIT.tar.bz2
x265_$X265_VERSION.tar.gz 40b1ea0453e0309f0eba934e0ddf533f8f6295966679e8894e8f1c1c8d5e1210 https://bitbucket.org/multicoreware/x265_git/downloads/x265_$X265_VERSION.tar.gz
zimg-$ZIMG_VERSION.tar.gz be89390f13a5c9b2388ce0f44a5e89364a20c1c57ce46d382b1fcc3967057577 https://github.com/sekrit-twc/zimg/archive/refs/tags/release-$ZIMG_VERSION.tar.gz
freetype-$FREETYPE_VERSION.tar.xz 93cd47eb719c325107f2d3cf087d06299e944c3b48a40b55537302304dea1dd5 https://download.savannah.gnu.org/releases/freetype/freetype-$FREETYPE_VERSION.tar.xz
harfbuzz-$HARFBUZZ_VERSION.tar.xz d07a007327277708a2a73ae437887cdbaf282937f6d03ca5467723e9099af586 https://github.com/harfbuzz/harfbuzz/releases/download/$HARFBUZZ_VERSION/harfbuzz-$HARFBUZZ_VERSION.tar.xz
"

FFMPEG_CONFIGURE=(
  --enable-gpl --enable-libx264 --enable-libx265 --enable-libzimg
  --enable-libfreetype --enable-libharfbuzz
  --disable-autodetect --enable-zlib --enable-bzlib --enable-iconv
  --disable-network --disable-ffplay --disable-doc --disable-debug
  --enable-static --disable-shared --pkg-config-flags=--static
)
# (--disable-autodetect leaves the Mac's encoders out unless they are asked for)
if [ "$(uname -s)" = Darwin ]; then FFMPEG_CONFIGURE+=(--enable-videotoolbox); fi

# What oncemore asks of these programs, looked for after the build. A filter
# the engine uses belongs here (tests/test_bundled_ffmpeg.py compares).
FILTERS="
  adelay aeval aevalsrc afade afftdn aformat alimiter alphaextract
  alphamerge amix amultiply anullsrc apad aresample areverse asetnsamples
  asetpts asplit atrim bandpass blend bwdif color colorchannelmixer
  colorcorrect colorkey concat crop cropdetect decimate drawbox drawtext
  ebur128 eq fade fieldmatch format fps gblur geq hflip highpass hue
  interlace loop loudnorm lowpass metadata movie null overlay pad pan rotate
  scale select sendcmd setdar setfield setparams setpts setsar showwavespic
  sidechaincompress sidedata silencedetect silenceremove sine split testsrc2
  threshold tonemap tpad transpose trim vflip volume vstack xfade yadif
  zoompan zscale
"
ENCODERS="aac ac3 flac libx264 libx265 mjpeg mpeg2video pcm_bluray pcm_dvd pcm_s16be
  pcm_s16le pcm_s24le png"
if [ "$(uname -s)" = Darwin ]; then ENCODERS="$ENCODERS h264_videotoolbox hevc_videotoolbox"; fi
BSFS="dca_core dump_extra filter_units h264_metadata h264_mp4toannexb hevc_metadata
  hevc_mp4toannexb"

sha256() {
  if command -v shasum >/dev/null; then shasum -a 256 "$1"; else sha256sum "$1"; fi | cut -d' ' -f1
}

# the cache key: this script (versions, checksums, flags) and the architecture
STAMP="$(sha256 "$0" | cut -c1-16)-$ARCH"
WORK="$CACHE/$STAMP"
PREFIX="$WORK/prefix"
mkdir -p "$CACHE/src"

echo "==> sources"
while read -r file sum url; do
  [ -n "$file" ] || continue
  dest="$CACHE/src/$file"
  if [ ! -f "$dest" ] || [ "$(sha256 "$dest")" != "$sum" ]; then
    curl -fsSL --retry 3 -o "$dest.part" "$url"
    mv "$dest.part" "$dest"
  fi
  got="$(sha256 "$dest")"
  [ "$got" = "$sum" ] || { echo "checksum mismatch for $file: $got" >&2; rm -f "$dest"; exit 1; }
done <<< "$SOURCES"

if [ ! -x "$PREFIX/bin/ffmpeg" ] || [ ! -x "$PREFIX/bin/ffprobe" ]; then
  rm -rf "$WORK"
  mkdir -p "$WORK/build" "$PREFIX"
  B="$WORK/build"
  EXTRA_LIBS=""
  if [ "$(uname -s)" = Darwin ]; then
    export MACOSX_DEPLOYMENT_TARGET=12.0
    export CC="clang -arch $ARCH" CXX="clang++ -arch $ARCH"
    # macOS keeps iconv in libiconv, not in libSystem; x265 and zimg are C++
    EXTRA_LIBS="-liconv -lc++"
  fi
  export PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig"
  export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig"   # only what is built here

  echo "==> x264"
  tar -xjf "$CACHE/src/x264-$X264_COMMIT.tar.bz2" -C "$B"
  (cd "$B/x264-$X264_COMMIT" &&
    ./configure --prefix="$PREFIX" --enable-static --disable-cli --enable-pic \
      --disable-opencl --disable-lavf --disable-swscale --disable-ffms --disable-gpac \
      --disable-lsmash &&
    make -j"$JOBS" && make install)

  echo "==> x265 $X265_VERSION (10 bit)"
  tar -xzf "$CACHE/src/x265_$X265_VERSION.tar.gz" -C "$B"
  X265_CMAKE=(-DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$PREFIX"
    -DHIGH_BIT_DEPTH=ON -DENABLE_SHARED=OFF -DENABLE_CLI=OFF -DENABLE_LIBNUMA=OFF)
  if [ "$(uname -s)" = Darwin ]; then
    X265_CMAKE+=(-DCMAKE_OSX_ARCHITECTURES="$ARCH"
      -DCMAKE_OSX_DEPLOYMENT_TARGET="$MACOSX_DEPLOYMENT_TARGET")
    # (x265 never asks a Mac for SVE: code for it would only take room)
    if [ "$ARCH" = arm64 ]; then X265_CMAKE+=(-DENABLE_SVE=OFF -DENABLE_SVE2=OFF); fi
  fi
  (cd "$B/x265_$X265_VERSION" &&
    cmake -S source -B build-10bit -G Ninja "${X265_CMAKE[@]}" &&
    cmake --build build-10bit -j "$JOBS" && cmake --install build-10bit)

  echo "==> zimg $ZIMG_VERSION"
  tar -xzf "$CACHE/src/zimg-$ZIMG_VERSION.tar.gz" -C "$B"
  (cd "$B/zimg-release-$ZIMG_VERSION" &&
    # (Homebrew's libtoolize has a g in front; zimg.pc names what C++ needs)
    if ! command -v libtoolize >/dev/null; then export LIBTOOLIZE=glibtoolize; fi &&
    if [ "$(uname -s)" = Darwin ]; then export STL_LIBS=-lc++; else export STL_LIBS="-lstdc++ -lm"; fi &&
    ./autogen.sh &&
    ./configure --prefix="$PREFIX" --disable-shared --enable-static --with-pic &&
    make -j"$JOBS" && make install)

  echo "==> FreeType"
  tar -xJf "$CACHE/src/freetype-$FREETYPE_VERSION.tar.xz" -C "$B"
  (cd "$B/freetype-$FREETYPE_VERSION" &&
    ./configure --prefix="$PREFIX" --enable-static --disable-shared --with-pic \
      --with-zlib=no --with-bzip2=no --with-png=no --with-harfbuzz=no --with-brotli=no &&
    make -j"$JOBS" && make install)

  echo "==> HarfBuzz"
  tar -xJf "$CACHE/src/harfbuzz-$HARFBUZZ_VERSION.tar.xz" -C "$B"
  (cd "$B/harfbuzz-$HARFBUZZ_VERSION" &&
    meson setup build --prefix="$PREFIX" --libdir=lib --buildtype=release \
      --default-library=static -Dfreetype=enabled -Dglib=disabled -Dgobject=disabled \
      -Dcairo=disabled -Dchafa=disabled -Dpng=disabled -Dzlib=disabled -Dicu=disabled \
      -Dgraphite2=disabled -Dcoretext=disabled -Draster=disabled -Dvector=disabled \
      -Dgpu=disabled -Dgpu_demo=disabled -Dsubset=disabled -Dtests=disabled \
      -Dintrospection=disabled -Ddocs=disabled -Dutilities=disabled -Dbenchmark=disabled &&
    meson compile -C build -j "$JOBS" && meson install -C build)

  echo "==> FFmpeg $FFMPEG_VERSION"
  tar -xJf "$CACHE/src/ffmpeg-$FFMPEG_VERSION.tar.xz" -C "$B"
  (cd "$B/ffmpeg-$FFMPEG_VERSION" &&
    { ./configure --prefix="$PREFIX" ${CC:+--cc="$CC"} ${CXX:+--cxx="$CXX"} \
      --extra-cflags="-I$PREFIX/include" --extra-ldflags="-L$PREFIX/lib" \
      ${EXTRA_LIBS:+--extra-libs="$EXTRA_LIBS"} \
      "${FFMPEG_CONFIGURE[@]}" || { tail -n 25 ffbuild/config.log >&2; exit 1; }; } &&
    make -j"$JOBS" && make install)
  strip "$PREFIX/bin/ffmpeg" "$PREFIX/bin/ffprobe"

  # licences of what is inside the programs
  L="$PREFIX/licenses"
  mkdir -p "$L"
  cp "$B/ffmpeg-$FFMPEG_VERSION/COPYING.GPLv2" "$L/FFmpeg-COPYING.GPLv2"
  cp "$B/ffmpeg-$FFMPEG_VERSION/LICENSE.md" "$L/FFmpeg-LICENSE.md"
  cp "$B/x264-$X264_COMMIT/COPYING" "$L/x264-COPYING"
  cp "$B/x265_$X265_VERSION/COPYING" "$L/x265-COPYING"
  cp "$B/zimg-release-$ZIMG_VERSION/COPYING" "$L/zimg-COPYING"
  cp "$B/freetype-$FREETYPE_VERSION/LICENSE.TXT" "$L/FreeType-LICENSE.TXT"
  cp "$B/freetype-$FREETYPE_VERSION/docs/GPLv2.TXT" "$L/FreeType-GPLv2.TXT"
  cp "$B/harfbuzz-$HARFBUZZ_VERSION/COPYING" "$L/HarfBuzz-COPYING"
  rm -rf "$B"
fi

echo "==> checking the programs"
# (the lists are read whole: grep -q would stop ffmpeg midway, and pipefail fails)
have() {   # have <what> <the list's names> <name>...: each name is in the list
  local what="$1" names="$2" name missing=""
  shift 2
  for name in "$@"; do
    grep -qxF -- "$name" <<< "$names" || missing="$missing $name"
  done
  [ -z "$missing" ] || { echo "ffmpeg has no $what:$missing" >&2; exit 1; }
}
# shellcheck disable=SC2086   # (the lists are words)
{
  have filter "$("$PREFIX/bin/ffmpeg" -hide_banner -filters | awk '{print $2}')" $FILTERS
  have encoder "$("$PREFIX/bin/ffmpeg" -hide_banner -encoders | awk '{print $2}')" $ENCODERS
  have "bitstream filter" "$("$PREFIX/bin/ffmpeg" -hide_banner -bsfs | awk '{print $1}')" $BSFS
}
# Ten pictures as a 4K Blu-ray has them: ordinary colours to HDR10 (zimg), then
# HEVC by the disc's rules. x265 turns those rules off with one line in the log
# and no error when it does not like what it is given.
CHECK="$WORK/check"
rm -rf "$CHECK"; mkdir -p "$CHECK"
"$PREFIX/bin/ffmpeg" -hide_banner -nostdin -y -f lavfi -i testsrc2=size=3840x2160:rate=24000/1001 \
  -frames:v 10 -vf "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709,\
zscale=t=smpte2084:p=bt2020:m=bt2020nc:r=tv:npl=203,format=yuv420p10le,setsar=1,sidedata=mode=delete,\
setparams=range=tv:color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc" \
  -c:v libx265 -preset medium -crf 18 -profile:v main10 -pix_fmt yuv420p10le \
  -maxrate 50000000 -bufsize 50000000 -forced-idr 1 -aspect 16:9 \
  -color_primaries bt2020 -color_trc smpte2084 -colorspace bt2020nc \
  -x265-params "uhd-bd=1:level-idc=5.1:high-tier=1:keyint=24:min-keyint=1:open-gop=0:hrd=1:aud=1:\
repeat-headers=1:slices=1:hdr10=1:hdr10-opt=1:chromaloc=2:\
master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50):max-cll=0,0" \
  -f hevc "$CHECK/uhd.hevc" 2> "$CHECK/log" || { cat "$CHECK/log" >&2; exit 1; }
if grep -i "disabled" "$CHECK/log" >&2; then echo "x265 does not keep to the 4K disc's rules" >&2; exit 1; fi
got="$("$PREFIX/bin/ffprobe" -v error -select_streams v:0 -of default=nw=1:nk=1 \
  -show_entries stream=profile,width,height,pix_fmt,level,color_transfer,color_primaries \
  "$CHECK/uhd.hevc" | sort | tr '\n' ' ')"
want="153 2160 3840 bt2020 Main 10 smpte2084 yuv420p10le "
[ "$(tr ' ' '\n' <<< "$got" | sort | tr -d '\n')" = "$(tr ' ' '\n' <<< "$want" | sort | tr -d '\n')" ] ||
  { echo "the 4K pictures are not what the disc needs: $got" >&2; exit 1; }
rm -rf "$CHECK"
if [ "$(uname -s)" = Darwin ]; then
  # only system libraries: nothing from Homebrew or this build's prefix
  if otool -L "$PREFIX/bin/ffmpeg" "$PREFIX/bin/ffprobe" | tail -n +2 \
      | grep -vE '^\S|^\s+(/usr/lib/|/System/Library/)'; then
    echo "the programs link libraries outside macOS" >&2; exit 1
  fi
fi

rm -rf "$OUTDIR"
mkdir -p "$OUTDIR/sources"
cp "$PREFIX/bin/ffmpeg" "$PREFIX/bin/ffprobe" "$OUTDIR/"
cp -R "$PREFIX/licenses" "$OUTDIR/licenses"
while read -r file sum url; do
  [ -n "$file" ] && cp "$CACHE/src/$file" "$OUTDIR/sources/"
done <<< "$SOURCES"
cat > "$OUTDIR/README.txt" <<EOF
ffmpeg and ffprobe for oncemore

FFmpeg $FFMPEG_VERSION (https://ffmpeg.org) with x264 ($X264_COMMIT),
x265 $X265_VERSION (10 bit), zimg $ZIMG_VERSION, FreeType $FREETYPE_VERSION and
HarfBuzz $HARFBUZZ_VERSION, built by macos/build_ffmpeg.sh in oncemore's
repository (https://github.com/kajisho5/oncemore). Configured with:

  ${FFMPEG_CONFIGURE[*]}

Because x264 and x265 are included, these programs are licensed under the GNU
General Public License, version 2 or later (licenses/FFmpeg-COPYING.GPLv2).
FreeType is used under the GPLv2 option of its licence, HarfBuzz and zimg
under their own licences (licenses/). The source code of all six, exactly as
built, is attached to each oncemore release on GitHub, next to the app.
EOF
du -sh "$OUTDIR/ffmpeg" "$OUTDIR/ffprobe"
echo "==> $OUTDIR"
