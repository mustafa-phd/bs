#!/usr/bin/env bash
# Fast native Blood build & Bloodshot preview helper (zero headless Chrome).
# Enforces verified blood 0.0.28 compiler optimization & parallelism flags:
#   BLOOD_CPU=x86-64-v3, BLOOD_JOBS=$(nproc || 4), BLOOD_THREADS=$(nproc || 4),
#   blood build --release --opt=3 --lto=thin (with clean fallback if LTO unavailable),
# and Bloodshot native acceleration/caching:
#   BLOODSHOT_TRACE=auto, BLOODSHOT_SPP=32 (preview), BLOODSHOT_CACHE_DIR=.blood-cache/bloodshot,
#   native `bloodshot project preview` and `--stills/--at/--crop/--set` workflows.
set -euo pipefail

export PATH="${HOME}/.blood/bin:${HOME}/.local/bin:${PATH}"

BLOOD="${BLOOD:-blood}"
BLOODSHOT="${BLOODSHOT:-bloodshot}"
BLOOD_DB="${BLOOD_DB:-${PWD}/.blood-db}"
HOST_ARCH="$(uname -m 2>/dev/null || true)"
DEFAULT_BLOOD_CPU=""
if [ "${HOST_ARCH}" = "x86_64" ]; then
  DEFAULT_BLOOD_CPU="x86-64-v3"
fi
BLOOD_CPU="${BLOOD_CPU:-${DEFAULT_BLOOD_CPU}}"
BLOOD_JOBS="${BLOOD_JOBS:-$(nproc 2>/dev/null || echo 4)}"
BLOOD_THREADS="${BLOOD_THREADS:-${BLOOD_JOBS}}"
BLOOD_BUILD_OPT="${BLOOD_BUILD_OPT:-3}"
BLOOD_BUILD_LTO="${BLOOD_BUILD_LTO:-thin}"
BLOODSHOT_TRACE="${BLOODSHOT_TRACE:-auto}"
BLOODSHOT_SPP="${BLOODSHOT_SPP:-32}"
BLOODSHOT_CACHE_DIR="${BLOODSHOT_CACHE_DIR:-${PWD}/.blood-cache/bloodshot}"
PREVIEW_SIZE="${PREVIEW_SIZE:-1280x720}"
PREVIEW_SCALE="${PREVIEW_SCALE:-1}"
PREVIEW_STILLS="${PREVIEW_STILLS:-f0,f30,f60}"

if [ -n "${BLOOD_CPU}" ]; then
  export BLOOD_CPU
fi
export BLOOD_JOBS BLOOD_THREADS BLOODSHOT_TRACE BLOODSHOT_SPP BLOODSHOT_CACHE_DIR

FROZEN_FLAG=""
if [ -f "package.lock" ]; then
  FROZEN_FLAG="--frozen"
fi

cmd="${1:-help}"
shift || true

case "$cmd" in
  print-config)
    cat <<EOF
BLOOD=${BLOOD}
BLOOD_DB=${BLOOD_DB}
BLOOD_CPU=${BLOOD_CPU}
BLOOD_JOBS=${BLOOD_JOBS}
BLOOD_THREADS=${BLOOD_THREADS}
BLOOD_BUILD_FLAGS=--release --opt=${BLOOD_BUILD_OPT} --lto=${BLOOD_BUILD_LTO}
BLOODSHOT_TRACE=${BLOODSHOT_TRACE}
BLOODSHOT_SPP=${BLOODSHOT_SPP}
BLOODSHOT_CACHE_DIR=${BLOODSHOT_CACHE_DIR}
PREVIEW_SIZE=${PREVIEW_SIZE}
PREVIEW_SCALE=${PREVIEW_SCALE}
EOF
    ;;
  build)
    entry="${1:?usage: build-render-fast.sh build <entry> <out_bin>}"
    out_bin="${2:?usage: build-render-fast.sh build <entry> <out_bin>}"
    mkdir -p "${BLOOD_DB}" "$(dirname "${out_bin}")" "${BLOODSHOT_CACHE_DIR}"
    if [ -f "package.lock" ]; then
      "${BLOOD}" pkg fetch
    fi
    if "${BLOOD}" --db "${BLOOD_DB}" ${FROZEN_FLAG} build --release "--opt=${BLOOD_BUILD_OPT}" "--lto=${BLOOD_BUILD_LTO}" "${entry}" -o "${out_bin}"; then
      exit 0
    fi
    echo "WARN: --lto=${BLOOD_BUILD_LTO} failed; falling back to --release --opt=${BLOOD_BUILD_OPT}" >&2
    "${BLOOD}" --db "${BLOOD_DB}" ${FROZEN_FLAG} build --release "--opt=${BLOOD_BUILD_OPT}" "${entry}" -o "${out_bin}"
    ;;
  project-preview)
    project="${1:?usage: build-render-fast.sh project-preview <project> <out_dir> [extra_args...]}"
    out_dir="${2:?usage: build-render-fast.sh project-preview <project> <out_dir> [extra_args...]}"
    shift 2
    mkdir -p "${out_dir}" "${BLOODSHOT_CACHE_DIR}"
    exec "${BLOODSHOT}" project preview "${project}" \
      --size "${PREVIEW_SIZE}" --scale "${PREVIEW_SCALE}" \
      --stills "${out_dir}" --at "${PREVIEW_STILLS}" "$@"
    ;;
  stills)
    film_bin="${1:?usage: build-render-fast.sh stills <film_bin> <out_dir> [extra_args...]}"
    out_dir="${2:?usage: build-render-fast.sh stills <film_bin> <out_dir> [extra_args...]}"
    shift 2
    mkdir -p "${out_dir}" "${BLOODSHOT_CACHE_DIR}"
    exec "${film_bin}" \
      --size "${PREVIEW_SIZE}" --scale "${PREVIEW_SCALE}" \
      --stills "${out_dir}" --at "${PREVIEW_STILLS}" "$@"
    ;;
  *)
    echo "Usage: $0 <print-config|build|project-preview|stills> [args...]"
    ;;
esac
