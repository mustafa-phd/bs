#!/usr/bin/env bash
# Local toolchain bootstrapper for mustafa-phd/bs look-dev & 100/100 visual QA gate.
# Verifies/installs Blood 0.0.28 (SHA-256 verified) and checks clang >= 16, bloodshot,
# ffmpeg, ffprobe, and glslc. Stores zero secrets or credentials.
set -euo pipefail

export PATH="${HOME}/.blood/bin:${HOME}/.local/bin:${PATH}"
BLOOD_VER="${BLOOD_VER:-0.0.28}"
STRICT_MEDIA="${STRICT_MEDIA:-0}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

echo "=== [1/4] Checking Clang >= 16 ==="
if ! command -v clang >/dev/null 2>&1; then
  echo "ERROR: clang 16+ is required but not found in PATH" >&2
  exit 1
fi
clang_major="$(clang --version | head -n1 | sed -E 's/.*version ([0-9]+).*/\1/')"
echo "  [OK] clang major version: ${clang_major}"
if [ "${clang_major}" -lt 16 ]; then
  echo "ERROR: Clang 16+ required (found ${clang_major})" >&2
  exit 1
fi

echo "=== [2/4] Checking Blood ${BLOOD_VER} ==="
if ! command -v blood >/dev/null 2>&1; then
  platform="$(uname -sm)"
  case "${platform}" in
    "Darwin arm64") host="macos-arm64" ;;
    "Linux x86_64") host="linux-x86_64" ;;
    "Linux aarch64") host="linux-arm64" ;;
    *) echo "ERROR: unsupported platform ${platform}" >&2; exit 1 ;;
  esac
  mkdir -p "${HOME}/.blood/bin"
  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp}"' EXIT
  archive="blood-${BLOOD_VER}-${host}.tar.gz"
  base="https://github.com/anomalyco/blood/releases/download/v${BLOOD_VER}"
  echo "  Downloading ${archive} + SHA256SUMS.txt..."
  curl -fsSL "${base}/${archive}" -o "${tmp}/${archive}"
  curl -fsSL "${base}/SHA256SUMS.txt" -o "${tmp}/SHA256SUMS.txt"
  (
    cd "${tmp}"
    grep "  ${archive}\$" SHA256SUMS.txt > archive.sha256
    if command -v sha256sum >/dev/null 2>&1; then
      sha256sum -c archive.sha256
    else
      shasum -a 256 -c archive.sha256
    fi
  )
  tar -xzf "${tmp}/${archive}" -C "${HOME}/.blood/bin"
fi
blood --version

echo "=== [3/4] Fetching locked Blood packages from package.lock ==="
if [ -f "${REPO_ROOT}/package.lock" ]; then
  (cd "${REPO_ROOT}" && blood pkg fetch)
else
  echo "  [SKIP] no package.lock found at ${REPO_ROOT}"
fi

echo "=== [4/4] Checking Bloodshot / FFmpeg / glslc ==="
missing_media=0
for tool in bloodshot ffmpeg ffprobe glslc; do
  if command -v "${tool}" >/dev/null 2>&1; then
    echo "  [OK] ${tool} -> $(command -v "${tool}")"
  else
    echo "  [MISSING] ${tool}"
    missing_media=1
  fi
done

if [ "${missing_media}" -ne 0 ]; then
  echo "  Hint: install ffmpeg/ffprobe via apt/brew, glslc via shaderc/Vulkan SDK, and bloodshot via Bloodshot release."
fi
if [ "${STRICT_MEDIA}" = "1" ] && [ "${missing_media}" -ne 0 ]; then
  echo "ERROR: STRICT_MEDIA=1 and one or more media/shader binaries are missing." >&2
  exit 1
fi
echo "Toolchain check complete."
