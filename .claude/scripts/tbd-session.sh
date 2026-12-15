#!/bin/bash
# Ensure the tbd CLI is available and run `tbd prime`.
# Installed by: tbd setup --auto. Runs on SessionStart and PreCompact.
#
# Local-first when the installed CLI can read this repository's tbd_format. Otherwise,
# run the exact version recorded by setup in .tbd/config.yml, under a 14-day supply-chain
# cool-off (see tbd_run_configured_fallback). Keeping the pin in config avoids rewriting
# this script for every compatible patch.

# Keep the session's selected Node and npm ahead of additional search locations.
# An explicit TBD_HOOK_PATH_PREFIX intentionally overrides that search order.
if [ "${TBD_HOOK_PATH_PREFIX+x}" = x ]; then
  if [ -n "$TBD_HOOK_PATH_PREFIX" ]; then
    export PATH="$TBD_HOOK_PATH_PREFIX${PATH:+:$PATH}"
  fi
else
  export PATH="${PATH:+$PATH:}$HOME/.local/bin:$HOME/bin:/usr/local/bin"
fi

# Resolve the repository from this script's fixed install location (.claude/scripts/ or
# .codex/), never by searching ancestors or asking git.
script_path=${BASH_SOURCE[0]}
script_parent=${script_path%/*}
if [ "$script_parent" = "$script_path" ]; then
  script_parent=.
fi
if ! script_dir=$(CDPATH= cd -- "$script_parent" && pwd -P); then
  echo "[tbd] Cannot resolve the session hook directory." >&2
  exit 1
fi
case "$script_dir" in
  */.claude/scripts) repo_root=${script_dir%/.claude/scripts} ;;
  */.codex) repo_root=${script_dir%/.codex} ;;
  *)
    echo "[tbd] Unexpected session hook location: $script_dir" >&2
    exit 1
    ;;
esac
repo_root=${repo_root:-/}
if [ ! -f "$repo_root/.tbd/config.yml" ]; then
  echo "[tbd] Cannot locate repository .tbd/config.yml at $repo_root." >&2
  exit 1
fi
if ! cd -- "$repo_root"; then
  echo "[tbd] Cannot enter repository root: $repo_root" >&2
  exit 1
fi

tbd_require_node() {
  if ! command -v node &> /dev/null; then
    echo "[tbd] Node.js is required to run tbd." >&2
    return 1
  fi
  node -e 'if (!(function supportsVersion(version, minimumVersion) {
		const match = /^(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/u.exec(version);
		if (match === null) return false;
		const current = match.slice(1, 4).map(Number);
		const minimum = minimumVersion.split(".").map(Number);
		for (let index = 0; index < minimum.length; index += 1) if (current[index] !== minimum[index]) return current[index] > minimum[index];
		return !match[4]?.startsWith("-");
	})(process.versions.node, "22.12.0")) {console.error('\''[tbd] tbd requires Node.js 22.12.0 or newer; current runtime is '\'' + process.versions.node + '\''. Upgrade Node.js before running tbd.'\''); process.exit(1);}'
}

tbd_version_at_least() {
  node -e 'process.exit((function supportsVersion(version, minimumVersion) {
		const match = /^(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/u.exec(version);
		if (match === null) return false;
		const current = match.slice(1, 4).map(Number);
		const minimum = minimumVersion.split(".").map(Number);
		for (let index = 0; index < minimum.length; index += 1) if (current[index] !== minimum[index]) return current[index] > minimum[index];
		return !match[4]?.startsWith("-");
	})(process.argv[1], process.argv[2]) ? 0 : 1)' "$1" "$2"
}

# Older full prime refreshes the doc cache and can rewrite tracked configuration.
# Its brief path and custom PRIME.md override are safe reads. Keep custom orientation
# unless the caller explicitly requests exported defaults or a brief view.
tbd_prime_requires_brief() {
  local version=$1
  shift
  local export_requested=0
  for arg in "$@"; do
    case "$arg" in
      --brief) return 1 ;;
      --export) export_requested=1 ;;
    esac
  done
  if [ "$export_requested" -eq 0 ] && [ -f .tbd/PRIME.md ]; then
    return 1
  fi
  if tbd_version_at_least "$version" 0.12.0; then
    return 1
  fi
  echo "[tbd] get-tbd@$version uses brief orientation to preserve tracked configuration. Full orientation and review operations require tbd 0.12.0 or newer." >&2
  return 0
}

tbd_configured_fallback_version() {
  local config_path=$1
  local line configured_fallback_version
  local version_pattern='^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$'

  while IFS= read -r line; do
    if [[ $line =~ ^tbd_fallback_version:[[:space:]]*([^[:space:]]+)[[:space:]]*$ ]]; then
      configured_fallback_version=${BASH_REMATCH[1]}
      if [[ $configured_fallback_version =~ $version_pattern ]]; then
        printf '%s\n' "$configured_fallback_version"
        return 0
      fi
      return 1
    fi
  done < "$config_path"
  return 1
}

tbd_shared_layout_format() {
  local common_dir=.git line
  if [ -f .git ]; then
    if ! common_dir=$(git rev-parse --git-common-dir 2>/dev/null); then
      echo "[tbd] Cannot locate this worktree's shared format; check Git and bring this branch up to date." >&2
      return 1
    fi
  fi
  if [ -f "$common_dir/tbd/layout.yml" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      if [[ $line =~ ^tbd_format:[[:space:]]*(f[0-9]+)[[:space:]]*$ ]]; then
        printf '%s\n' "${BASH_REMATCH[1]}"
        return 0
      fi
    done < "$common_dir/tbd/layout.yml"
    echo "[tbd] Cannot read the format stamp in $common_dir/tbd/layout.yml; inspect it with a compatible tbd." >&2
    return 1
  fi
  return 0
}

tbd_launcher_recognizes_layout() {
  case "$1" in
    ""|f01|f02|f03|f04|f05|f06|f07|f08|f09) return 0 ;;
    *) return 1 ;;
  esac
}

tbd_local_can_read_repository() {
  local checkout_format shared_format
  command -v tbd &> /dev/null || return 1
  checkout_format=$(tbd config get tbd_format 2>/dev/null) || return 1
  if ! shared_format=$(tbd_shared_layout_format 2>/dev/null) ||
    ! tbd_launcher_recognizes_layout "$shared_format" || [[ $shared_format > $checkout_format ]]; then
    tbd config get tbd_format --effective >/dev/null 2>&1 || return 1
  fi
  return 0
}

TBD_FALLBACK_COOL_OFF_DAYS=14

tbd_fallback_cutoff() {
  local cutoff
  if ! command -v node &> /dev/null; then
    echo "[tbd] node is required to compute the cool-off cutoff for the npx fallback." >&2
    return 1
  fi
  if ! cutoff=$(node -e 'require("node:fs").mkdirSync(process.argv[2], {recursive: true}); console.log(new Date(Date.now() - Number(process.argv[1]) * 86400000).toISOString())' "$TBD_FALLBACK_COOL_OFF_DAYS" "${XDG_CACHE_HOME:-$HOME/.cache}/tbd-fallback-prefix") ||
    [[ ! $cutoff =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z$ ]]; then
    echo "[tbd] node failed to compute the cool-off cutoff for the npx fallback." >&2
    return 1
  fi
  printf '%s\n' "$cutoff"
}

# Run the configured fallback get-tbd@<pin> with "$@" under the cool-off, and return its
# exit status. Read and validate the exact pin first, so a malformed or hand-edited config
# value never becomes an executable package spec.
tbd_run_configured_fallback() {
  local configured_fallback_version cutoff status shared_format minimum_version
  if ! configured_fallback_version=$(tbd_configured_fallback_version ".tbd/config.yml"); then
    echo "[tbd] .tbd/config.yml does not contain a valid exact tbd_fallback_version." >&2
    echo "[tbd] Run a current 'tbd setup --auto' to repair the managed launcher." >&2
    return 1
  fi
  shared_format=$(tbd_shared_layout_format) || return 1
  if ! tbd_launcher_recognizes_layout "$shared_format"; then
    echo "[tbd] This launcher cannot verify fallback support for shared format $shared_format." >&2
    echo "[tbd] Install a tbd that reads $shared_format or bring this branch up to date with its activation commit." >&2
    return 1
  fi
  if [ "$shared_format" = "f09" ]; then
    minimum_version=0.13.0
    if ! tbd_version_at_least "$configured_fallback_version" "$minimum_version"; then
      echo "[tbd] Shared format $shared_format requires get-tbd $minimum_version or newer; this checkout pins get-tbd@$configured_fallback_version." >&2
      echo "[tbd] Install a compatible tbd locally or bring this branch up to date with the activation commit." >&2
      return 1
    fi
  fi
  if ! command -v npx &> /dev/null; then
    if command -v tbd &> /dev/null; then
      echo "[tbd] Local tbd cannot read this repository format, and npx is unavailable." >&2
    else
      echo "[tbd] tbd CLI not found and npx is unavailable." >&2
    fi
    if cutoff=$(tbd_fallback_cutoff 2> /dev/null); then
      echo "[tbd] Install it with: npm install -g --ignore-scripts --before=$cutoff get-tbd@$configured_fallback_version" >&2
    else
      echo "[tbd] Install it with: npm install -g --ignore-scripts get-tbd@$configured_fallback_version" >&2
      echo "[tbd] Use a get-tbd release published at least $TBD_FALLBACK_COOL_OFF_DAYS days ago." >&2
    fi
    return 1
  fi
  if command -v tbd &> /dev/null; then
    echo "[tbd] Local tbd cannot read this repository format; using configured fallback get-tbd@$configured_fallback_version." >&2
  else
    echo "[tbd] tbd CLI not found; using configured fallback get-tbd@$configured_fallback_version." >&2
  fi
  if ! cutoff=$(tbd_fallback_cutoff); then
    return 1
  fi
  if [ "$1" = prime ]; then
    shift
    if tbd_prime_requires_brief "$configured_fallback_version" "$@"; then
      set -- prime "$@" --brief
    else
      set -- prime "$@"
    fi
  fi
  npx --yes --before="$cutoff" --ignore-scripts --cache="${XDG_CACHE_HOME:-$HOME/.cache}/tbd-fallback-npm" --prefix="${XDG_CACHE_HOME:-$HOME/.cache}/tbd-fallback-prefix" "get-tbd@$configured_fallback_version" "$@"
  status=$?
  if [ "$status" -ne 0 ]; then
    echo "[tbd] The get-tbd@$configured_fallback_version fallback exited with status $status." >&2
    echo "[tbd] If npm found no matching version, the pin was published after $cutoff and is still inside the $TBD_FALLBACK_COOL_OFF_DAYS-day cool-off." >&2
  fi
  return "$status"
}

tbd_require_node || exit $?

if tbd_local_can_read_repository; then
  # Mint this working directory's agent id once, before priming, so tbd start has an
  # identity to claim under. Idempotent: SessionStart fires again on resume, clear, and
  # compact, and re-running must not mint a second agent for the same session.
  # Failure here is never fatal - identity resolution falls back to a derived name, and
  # an agent that cannot name itself precisely should still get its briefing.
  tbd whoami --ensure-id --quiet >/dev/null 2>&1 || true
  local_version=$(tbd --version 2>/dev/null) || local_version=unknown
  if tbd_prime_requires_brief "$local_version" "$@"; then
    tbd prime "$@" --brief
  else
    tbd prime "$@"
  fi
  exit $?
fi

tbd_run_configured_fallback prime "$@"
exit $?
