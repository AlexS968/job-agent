#!/usr/bin/env bash
# Cache the original distribution archive and verify it before every extraction.
set -euo pipefail

properties=.mvn/wrapper/maven-wrapper.properties
url=$(sed -n 's/^distributionUrl=//p' "$properties")
# Apache Maven 3.9.11 official ZIP digest. A new wrapper version requires a new pin.
pinned=apache-maven-3.9.11-bin.zip
checksum=03e2d65d4483a3396980629f260e25cac0d8b6f7f2791e4dc20bc83f9514db8d0f05b0479e699a5f34679250c49c8e52e961262ded468a20de0be254d8207076
[[ $url =~ ^https://repo\.maven\.apache\.org/maven2/org/apache/maven/apache-maven/[0-9.]+/apache-maven-[0-9.]+-bin\.zip$ ]]
[[ $checksum =~ ^[0-9a-f]{128}$ ]]
name=${url##*/}
[[ $name == "$pinned" ]]
cache="$HOME/.m2/wrapper/dists/verified-archives/$checksum"
mkdir -p "$cache"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT

verify() {
  local sum
  sum=$(sha512sum "$1") || return
  [[ ${sum%% *} == "$checksum" ]]
}

archive="$cache/$name"
if [[ -f $archive ]] && ! verify "$archive"; then
  rm -f -- "$archive"
fi
if [[ ! -f $archive ]]; then
  curl --fail --silent --show-error --retry 2 --retry-delay 2 --retry-max-time 90 \
    --connect-timeout 10 --max-time 30 --output "$scratch/$name" "$url"
  verify "$scratch/$name" || { echo 'Maven distribution checksum mismatch' >&2; exit 1; }
  mv -- "$scratch/$name" "$archive"
fi
verify "$archive" || { echo 'Cached Maven distribution checksum mismatch' >&2; exit 1; }
unzip -q "$archive" -d "$scratch"
"$scratch/${name%-bin.zip}/bin/mvn" "$@"
