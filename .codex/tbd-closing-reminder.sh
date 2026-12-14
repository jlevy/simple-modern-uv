#!/bin/bash
# Remind about the close protocol after git push.
# Installed by: tbd setup --auto. Runs after every Bash tool call and reads the hook's
# JSON input on stdin.

# Resolve the repository from this script's fixed install location (.claude/hooks/ or
# .codex/), never by searching ancestors or asking git.
script_path=${BASH_SOURCE[0]}
script_parent=${script_path%/*}
if [ "$script_parent" = "$script_path" ]; then
  script_parent=.
fi
if ! script_dir=$(CDPATH= cd -- "$script_parent" && pwd -P); then
  echo "[tbd] Cannot resolve the closing hook directory." >&2
  exit 1
fi
case "$script_dir" in
  */.claude/hooks) repo_root=${script_dir%/.claude/hooks} ;;
  */.codex) repo_root=${script_dir%/.codex} ;;
  *)
    echo "[tbd] Unexpected closing hook location: $script_dir" >&2
    exit 1
    ;;
esac
repo_root=${repo_root:-/}
if [ ! -d "$repo_root/.tbd" ]; then
  exit 0
fi

# Keep the session's selected Node and npm ahead of additional search locations.
# An explicit TBD_HOOK_PATH_PREFIX intentionally overrides that search order.
if [ "${TBD_HOOK_PATH_PREFIX+x}" = x ]; then
  if [ -n "$TBD_HOOK_PATH_PREFIX" ]; then
    export PATH="$TBD_HOOK_PATH_PREFIX${PATH:+:$PATH}"
  fi
else
  export PATH="${PATH:+$PATH:}$HOME/.local/bin:$HOME/bin:/usr/local/bin"
fi

# Print yes when the hook input's command runs git push, and no otherwise. The parser
# separates commands and words as a shell does, so it finds `git -C dir push` or a push
# on a later line and ignores `echo git push`. Input that is not valid hook JSON exits 1,
# and so does a node that fails, each with a message.
tbd_detect_git_push() {
  if ! command -v node &> /dev/null; then
    echo "[tbd] node is required to read the closing hook input." >&2
    return 1
  fi
  if ! node -e 'const fs = require("node:fs");
const SINGLE_QUOTE = String.fromCharCode(39);
const SEPARATORS = new Set(["\n", ";", "&", "(", ")", "{", "|", "}"]);
const DECORATORS = new Set(["command", "env", "exec", "nohup", "sudo", "time", "timeout", "nice", "xargs"]);
const SHELLS = new Set(["bash", "dash", "ksh", "sh", "zsh"]);
const KEYWORDS = new Set(["!", "coproc", "do", "elif", "else", "if", "then", "until", "while"]);
const DECORATOR_VALUE_OPTIONS = {
  nice: new Set(["-n", "--adjustment"]),
  xargs: new Set(["-a", "-d", "-E", "-e", "-I", "-i", "-L", "-l", "-n", "-P", "-s", "--arg-file", "--delimiter", "--eof", "--replace", "--max-lines", "--max-args", "--max-procs", "--max-chars"]),
  env: new Set(["-C", "-S", "-u", "--chdir", "--split-string", "--unset"]),
  exec: new Set(["-a", "--argv0"]),
  sudo: new Set(["-C", "-D", "-R", "-T", "-g", "-h", "-p", "-u", "--chdir",
    "--chroot", "--command-timeout", "--group", "--host", "--prompt", "--user"]),
  time: new Set(["-f", "-o", "--format", "--output"]),
  timeout: new Set(["-k", "-s", "--kill-after", "--signal"]),
};
const GIT_VALUE_OPTIONS = new Set([
  "-C", "-c", "--config-env", "--exec-path", "--git-dir", "--namespace",
  "--super-prefix", "--work-tree",
]);
const GIT_TERMINAL_OPTIONS = new Set(["-h", "-v", "--help", "--list-cmds", "--version"]);
const SHELL_VALUE_OPTIONS = new Set(["+O", "+o", "-O", "-o", "--init-file", "--rcfile"]);
const MAX_NESTING = 4;
const TEXT_PUSH = /(?:^|[\r\n;&|(){}])[ \t]*git[ \t]+push(?:\s|$)/u;

function tokenize(command) {
  const tokens = [];
  let word = "";
  let quote = "";
  let escaped = false;
  const flush = () => {
    if (word !== "") tokens.push(word);
    word = "";
  };
  for (const char of command) {
    if (escaped) {
      if (char !== "\n") word += char;
      escaped = false;
    } else if (quote !== "") {
      if (char === quote) quote = "";
      else if (quote === "\"" && char === "\\") escaped = true;
      else word += char;
    } else if (char === "\\") {
      escaped = true;
    } else if (char === "\"" || char === SINGLE_QUOTE) {
      quote = char;
    } else if (SEPARATORS.has(char)) {
      flush();
      tokens.push(null);
    } else if (/\s/u.test(char)) {
      flush();
    } else {
      word += char;
    }
  }
  if (escaped) word += "\\";
  flush();
  return { tokens, unterminated: quote !== "" };
}

function isTerminalGitOption(token) {
  return GIT_TERMINAL_OPTIONS.has(token) || /^--(help|list-cmds|version)=/u.test(token);
}

function evalScript(words) {
  return (words[0] === "--" ? words.slice(1) : words).join(" ");
}

function shellScript(words) {
  let sawC = false;
  for (let i = 0; i < words.length; i++) {
    const word = words[i];
    if (word === "--") return sawC && i + 1 < words.length ? words[i + 1] : "";
    if (SHELL_VALUE_OPTIONS.has(word)) i++;
    else if (/^-[A-Za-z]+$/u.test(word) && word.includes("c")) sawC = true;
    else if (!/^[-+]/u.test(word)) return sawC ? word : "";
  }
  return "";
}

function containsGitPush(command, depth) {
  const { tokens, unterminated } = tokenize(command);
  if (unterminated && TEXT_PUSH.test(command)) return true;
  const nestedPush = (script) =>
    depth < MAX_NESTING ? containsGitPush(script, depth + 1) : TEXT_PUSH.test(script);
  let atCommandStart = true;
  let scanningGit = false;
  let decorator = "";
  let timeoutDuration = false;
  let skipDecoratorValue = false;
  let skipGitValue = false;
  let script = null;
  for (const token of [...tokens, null]) {
    if (token === null) {
      if (script !== null && nestedPush(script.of(script.words))) return true;
      atCommandStart = true;
      scanningGit = false;
      decorator = "";
      timeoutDuration = false;
      skipDecoratorValue = false;
      skipGitValue = false;
      script = null;
    } else if (script !== null) {
      script.words.push(token);
    } else if (scanningGit) {
      if (skipGitValue) skipGitValue = false;
      else if (token === "push") return true;
      else if (isTerminalGitOption(token)) scanningGit = false;
      else if (GIT_VALUE_OPTIONS.has(token)) skipGitValue = true;
      else if (!token.startsWith("-")) scanningGit = false;
    } else if (atCommandStart) {
      if (skipDecoratorValue) skipDecoratorValue = false;
      else if (/^[A-Za-z_][A-Za-z0-9_]*=/u.test(token) || KEYWORDS.has(token)) continue;
      else if (token === "eval") script = { of: evalScript, words: [] };
      else if (DECORATORS.has(token)) {
        decorator = token;
        timeoutDuration = token === "timeout";
      } else if (DECORATOR_VALUE_OPTIONS[decorator]?.has(token)) skipDecoratorValue = true;
      else if (decorator !== "" && token.startsWith("-")) continue;
      else if (timeoutDuration) timeoutDuration = false;
      else if (token === "git" || token.endsWith("/git")) {
        scanningGit = true;
        atCommandStart = false;
      } else if (SHELLS.has(token.slice(token.lastIndexOf("/") + 1))) {
        script = { of: shellScript, words: [] };
      } else atCommandStart = false;
    }
  }
  return false;
}

let input;
try {
  input = JSON.parse(fs.readFileSync(0, "utf8"));
} catch {
  console.error("[tbd] The closing hook received invalid hook JSON on stdin.");
  process.exit(1);
}
const command = input?.tool_input?.command;
process.stdout.write(typeof command === "string" && containsGitPush(command, 0) ? "yes" : "no");
'; then
    echo "[tbd] The closing hook could not read its input with node." >&2
    return 1
  fi
}

if ! is_git_push=$(tbd_detect_git_push); then
  exit 1
fi
if [ "$is_git_push" != "yes" ]; then
  exit 0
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

# Same local-first selection and cool-off fallback as tbd-session.sh. Failures propagate,
# so a reminder that cannot run is visible instead of silently skipped.
if tbd_local_can_read_repository; then
  closing_text=$(tbd closing) || exit "$?"
else
  closing_text=$(tbd_run_configured_fallback closing) || exit "$?"
fi

# Both clients deliver structured PostToolUse feedback to the agent.
if [ -n "$closing_text" ]; then
  printf '%s' "$closing_text" | node -e '
    const additionalContext = require("node:fs").readFileSync(0, "utf8");
    console.log(JSON.stringify({
      hookSpecificOutput: { hookEventName: "PostToolUse", additionalContext }
    }));
  '
fi
