#!/usr/bin/env bash
# ==============================================================================
# install.sh: Zero-Dependency Remote Installer for agy-matt (ADR 0012)
# ==============================================================================
# Installs or updates the clean standalone 9-asset agy-matt plugin bundle directly
# into target projects (.agents/plugins/agy-matt) via GitHub release tarball or
# branch archive fallback. Also provides shared installer helpers when sourced
# with AGY_MATT_LIB_ONLY=1 by scripts/enable-in-project.sh.
#
# Usage (One-liner remote execution):
#   curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash
#   curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- /path/to/project
#
# Standalone execution:
#   ./scripts/install.sh [TARGET_PROJECT_DIR] [OPTIONS]
# ==============================================================================

set -euo pipefail

DEFAULT_REPO="satriyabajuhitam/agy-matt"
DEFAULT_BRANCH="main"
DEFAULT_BASE_URL="https://github.com"

RUNTIME_ASSETS=(
  "plugin.json"
  "hooks.json"
  "icon.png"
  "README.md"
  "skills"
  "agents"
  "rules"
  "scripts"
  "templates"
)

show_help() {
  cat << 'EOF'
Usage: install.sh [TARGET_DIR] [OPTIONS]

Zero-dependency remote installer & updater for agy-matt (ADR 0012).
Installs or updates the clean standalone 9-asset plugin bundle from GitHub into
workspace-scoped .agents/plugins/agy-matt.

Arguments:
  TARGET_DIR              Target project directory (default: current directory .)

Options:
  -t, --target <DIR>      Target project directory
  --update-projects <DIR> Scan workspace root <DIR> and update all projects with .agents/plugins/agy-matt from GitHub
  -r, --repo <OWNER/REPO> GitHub repository (default: satriyabajuhitam/agy-matt)
  -b, --branch <BRANCH>   GitHub branch for archive fallback (default: main)
  --release-url <URL>     Direct override URL for release tarball (agy-matt.tar.gz)
  --branch-url <URL>      Direct override URL for branch archive
  --base-url <URL>        Base GitHub URL (default: https://github.com)
  -h, --help              Show this help message and exit

Examples:
  # Install or update current project from GitHub
  curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash

  # Update all workspace projects from GitHub
  curl -fsSL https://raw.githubusercontent.com/satriyabajuhitam/agy-matt/main/scripts/install.sh | bash -s -- --update-projects /srv/agy-workspaces

  # Install into specific project directory
  ./scripts/install.sh /srv/workspaces/my-app
EOF
}

validate_repo_slug() {
  local val="$1"
  if [[ ! "$val" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || [[ "$val" == *".."* ]]; then
    echo "Error: Invalid --repo '$val'; expected 'owner/repo' without traversal segments." >&2
    exit 1
  fi
  local owner="${val%%/*}"
  local name="${val#*/}"
  if [[ "$owner" == "." || "$name" == "." ]]; then
    echo "Error: Invalid --repo '$val'; '.' is not permitted as owner or repository name." >&2
    exit 1
  fi
}

validate_branch_name() {
  local val="$1"
  if [[ ! "$val" =~ ^[A-Za-z0-9._/-]+$ ]] || [[ "$val" == *".."* ]] || [[ "$val" == *"//"* ]] || [[ "$val" == /* ]] || [[ "$val" == .* ]] || [[ "$val" == -* ]] || [[ "$val" == */ ]] || [[ "$val" == *. ]] || [[ "$val" == *.lock ]]; then
    echo "Error: Invalid --branch '$val'; traversal and leading dash characters are forbidden." >&2
    exit 1
  fi
}

validate_http_url() {
  local label="$1"
  local val="$2"
  if [[ ! "$val" =~ ^https?://[^[:space:]/]+([/?#:][^[:space:]]*)?$ ]]; then
    echo "Error: Invalid ${label} '${val}'; only http:// and https:// URLs without whitespace are permitted." >&2
    exit 1
  fi
}

# Bounded HTTP(S) download helper enforced by verify_integrity network safety rules
fetch_url() {
  local downloader="$1"
  local url="$2"
  local output_file="$3"
  if [[ ! "$url" =~ ^https?://[^[:space:]/]+([/?#:][^[:space:]]*)?$ ]]; then
    echo "Error: Invalid URL scheme '${url}'; only http:// and https:// URLs are permitted." >&2
    return 1
  fi
  if [[ "$downloader" == "curl" ]]; then
    curl -fsSL --proto '=http,https' --proto-redir '=http,https' --connect-timeout 10 --max-time 120 -o "$output_file" -- "$url"
  else
    if [[ "$url" == https://* ]]; then
      wget -q --https-only --max-redirect=5 --timeout 120 -O "$output_file" -- "$url"
    else
      wget -q --max-redirect=5 --timeout 120 -O "$output_file" -- "$url"
    fi
  fi
}

validate_confined_symlinks() {
  local root_dir="$1"
  if command -v python3 >/dev/null 2>&1; then
    if ! python3 -c '
import os, sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
for cur, dirs, files in os.walk(root, followlinks=False):
    for name in (*dirs, *files):
        entry = Path(cur) / name
        if entry.is_symlink():
            raw = os.readlink(entry)
            if "\x00" in raw or raw.startswith("/") or os.path.isabs(raw):
                print(f"Error: Staged bundle contains an unsafe absolute symlink: {entry} -> {raw!r}", file=sys.stderr)
                sys.exit(1)
            try:
                resolved = entry.resolve(strict=True)
            except OSError:
                print(f"Error: Staged bundle contains a broken or cyclic symlink: {entry}", file=sys.stderr)
                sys.exit(1)
            if resolved == root or not resolved.is_relative_to(root):
                print(f"Error: Staged bundle contains an escaping symlink: {entry} -> {raw!r}", file=sys.stderr)
                sys.exit(1)
' "${root_dir}"; then
      exit 1
    fi
  else
    local root_real
    root_real="$(cd -P "${root_dir}" && pwd)"
    while IFS= read -r -d '' link_path; do
      local raw_target
      raw_target="$(readlink "${link_path}" || true)"
      if [[ "${raw_target}" == /* ]]; then
        echo "Error: Staged bundle contains an unsafe absolute symlink: ${link_path} -> ${raw_target}" >&2
        exit 1
      fi
      if [[ ! -e "${link_path}" ]]; then
        echo "Error: Staged bundle contains a broken or cyclic symlink: ${link_path}" >&2
        exit 1
      fi
      local target_real
      if [[ -d "${link_path}" ]]; then
        target_real="$(cd -P "${link_path}" && pwd)"
      else
        local link_dir
        link_dir="$(cd -P "$(dirname "${link_path}")" && pwd)"
        target_real="$(cd -P "$(dirname "${link_dir}/${raw_target}")" && pwd)/$(basename "${raw_target}")"
      fi
      if [[ "${target_real}" == "${root_real}" || "${target_real}" != "${root_real}/"* ]]; then
        echo "Error: Staged bundle contains an escaping symlink: ${link_path} -> ${raw_target}" >&2
        exit 1
      fi
    done < <(find "${root_dir}" -type l -print0)
  fi
}

stage_runtime_assets_from_dir() {
  local source_root="$1"
  local dest_staging="${2:-${STAGING_DIR}}"
  if [[ -z "${source_root}" || ! -f "${source_root}/plugin.json" ]]; then
    echo "Error: Source bundle does not contain a valid agy-matt manifest (plugin.json missing)." >&2
    exit 1
  fi

  local asset=""
  local source_path=""
  for asset in "${RUNTIME_ASSETS[@]}"; do
    source_path="${source_root}/${asset}"
    if [[ ! -e "${source_path}" ]]; then
      if [[ -L "${source_path}" ]]; then
        echo "Error: Runtime asset '${asset}' is a broken or cyclic symlink: ${source_path}" >&2
      else
        echo "Error: Required runtime asset '${asset}' not found in source directory: ${source_path}" >&2
      fi
      exit 1
    fi
    if [[ ! -r "${source_path}" || ( -d "${source_path}" && ! -x "${source_path}" ) ]]; then
      echo "Error: Runtime asset '${asset}' is not readable: ${source_path}" >&2
      exit 1
    fi
    if ! cp -RP "${source_path}" "${dest_staging}/${asset}"; then
      echo "Error: Failed to copy runtime asset '${asset}' to staging" >&2
      exit 1
    fi
  done
}

sanitize_staged_bundle() {
  local stage_dir="$1"
  rm -rf "${stage_dir}/.git" "${stage_dir}/evals" "${stage_dir}/tests" "${stage_dir}/docs" \
         "${stage_dir}/PROJECT_STATE.md" "${stage_dir}/ARCHITECTURE.md" "${stage_dir}/.agents" \
         "${stage_dir}/.scratch" "${stage_dir}/CODING_STANDARDS.md" "${stage_dir}/GLOSSARY.md" \
         "${stage_dir}/hooks" "${stage_dir}/schemas"

  find "${stage_dir}" -depth -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  find "${stage_dir}" -type f \( -name "*.pyc" -o -name ".DS_Store" -o -name "Thumbs.db" -o -name "*.swp" \) -delete 2>/dev/null || true

  validate_confined_symlinks "${stage_dir}"

  if [[ ! -f "${stage_dir}/plugin.json" ]]; then
    echo "Error: Extracted bundle does not contain plugin.json." >&2
    exit 1
  fi

  if [[ -d "${stage_dir}/scripts" ]]; then
    if ! chmod -R +x "${stage_dir}/scripts" 2>/dev/null; then
      echo "Error: Failed to set executable permissions on ${stage_dir}/scripts" >&2
      exit 1
    fi
  fi
}

cleanup_legacy_plugin_declarations() {
  local skills_dir="$1"
  local config_file="$2"
  local extra_prefix_1="${3:-}"
  local extra_prefix_2="${4:-}"

  if [[ -d "${skills_dir}" ]]; then
    for f in "${skills_dir}"/*; do
      if [[ -L "$f" ]]; then
        local target
        target="$(readlink "$f" || true)"
        if [[ "$target" == *"agy-matt/skills"* ]] || \
           [[ -n "${extra_prefix_1}" && "$target" == "${extra_prefix_1}/skills"* ]] || \
           [[ -n "${extra_prefix_2}" && "$target" == "${extra_prefix_2}/skills"* ]]; then
          echo "Pruning legacy skill symlink: $(basename "$f")"
          rm -f "$f"
        fi
      fi
    done
  fi

  if [[ -f "${config_file}" ]]; then
    python3 -c '
import json, sys, os

path = sys.argv[1]
try:
    with open(path, "r") as f:
        data = json.load(f)
except Exception:
    sys.exit(0)

if not isinstance(data, dict):
    sys.exit(0)

entries = data.get("entries", [])
if not isinstance(entries, list):
    sys.exit(0)

new_entries = []
modified = False

for e in entries:
    if isinstance(e, dict):
        inc = e.get("include_only", [])
        if isinstance(inc, list) and "agy-matt" in inc:
            inc = [x for x in inc if x != "agy-matt"]
            modified = True
            if inc:
                e["include_only"] = inc
                new_entries.append(e)
        else:
            new_entries.append(e)
    else:
        new_entries.append(e)

if modified:
    if new_entries:
        data["entries"] = new_entries
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
        print("Cleaned up legacy agy-matt declaration from plugins.json.")
    else:
        os.remove(path)
        print("Removed obsolete plugins.json (was only declaring agy-matt).")
' "${config_file}" 2>/dev/null || true
  fi
}

is_self_hosting_repo() {
  local project_root="$1"
  local manifest="${project_root}/plugin.json"
  if [[ ! -f "${manifest}" || ! -r "${manifest}" ]]; then
    return 1
  fi
  if command -v python3 >/dev/null 2>&1; then
    python3 -c '
import json, sys
try:
    with open(sys.argv[1], "r", encoding="utf-8") as f:
        data = json.load(f)
    sys.exit(0 if isinstance(data, dict) and data.get("name") == "agy-matt" else 1)
except Exception:
    sys.exit(1)
' "${manifest}" 2>/dev/null
    return $?
  fi
  grep -Eq '"name"[[:space:]]*:[[:space:]]*"agy-matt"' "${manifest}" 2>/dev/null
}

check_consumer_script_drift() {
  local project_root="$1"
  if is_self_hosting_repo "${project_root}"; then
    return 0
  fi

  local scripts_dir="${project_root}/scripts"
  local internal_dir="${scripts_dir}/internal"
  if [[ -d "${scripts_dir}" && ( ! -r "${scripts_dir}" || ! -x "${scripts_dir}" ) ]]; then
    echo "Advisory: Unable to inspect ${scripts_dir} for legacy script drift (permission denied)." >&2
    return 0
  fi
  if [[ -d "${internal_dir}" && ( ! -r "${internal_dir}" || ! -x "${internal_dir}" ) ]]; then
    echo "Advisory: Unable to inspect ${internal_dir} for legacy script drift (permission denied)." >&2
    return 0
  fi

  local legacy_scripts=(
    "scripts/internal/resolve_ticket.py"
    "scripts/internal/verify_integrity.py"
    "scripts/internal/implement_spawn.py"
    "scripts/internal/report_phase.py"
  )
  local stale_files=()
  local rel_path=""
  for rel_path in "${legacy_scripts[@]}"; do
    local full_path="${project_root}/${rel_path}"
    if [[ -e "${full_path}" || -L "${full_path}" ]]; then
      stale_files+=("${rel_path}")
    fi
  done

  if [[ ${#stale_files[@]} -gt 0 ]]; then
    echo "[DRIFT-WARNING] Stale legacy agy-matt plugin scripts detected outside .agents/plugins/agy-matt/ in ${project_root}:" >&2
    for rel_path in "${stale_files[@]}"; do
      echo "  - ${rel_path}" >&2
    done
    echo "  Remediation: Remove the shadowed legacy copies above and invoke .agents/plugins/agy-matt/scripts/agy-matt instead." >&2
  fi
  return 0
}

install_bundle_to_project() {
  local project_root="$1"
  local staging_dir="$2"
  local agents_dir="${project_root}/.agents"
  local plugins_dir="${agents_dir}/plugins"
  local plugin_target="${plugins_dir}/agy-matt"
  local skills_dir="${agents_dir}/skills"
  local config_file="${agents_dir}/plugins.json"

  if [[ -L "${plugin_target}" ]]; then
    echo "Pruning legacy symlink at ${plugin_target}..."
    rm -f "${plugin_target}"
  fi

  cleanup_legacy_plugin_declarations "${skills_dir}" "${config_file}"

  if ! mkdir -p "${plugins_dir}" 2>/dev/null || [[ ! -w "${plugins_dir}" ]]; then
    echo "Error: Target plugins directory '${plugins_dir}' is not writable." >&2
    exit 1
  fi

  local tmp_target
  tmp_target="$(mktemp -d "${plugins_dir}/.agy-matt.tmp.XXXXXX")"
  if ! cp -R "${staging_dir}/." "${tmp_target}/"; then
    rm -rf "${tmp_target}" 2>/dev/null || true
    echo "Error: Failed to copy runtime bundle to staging path '${tmp_target}'" >&2
    exit 1
  fi
  chmod 755 "${tmp_target}"

  local backup_target=""
  if [[ -d "${plugin_target}" ]]; then
    backup_target="${plugins_dir}/.agy-matt.bak.$$"
    rm -rf "${backup_target}" 2>/dev/null || true
    if ! mv "${plugin_target}" "${backup_target}"; then
      rm -rf "${tmp_target}" 2>/dev/null || true
      echo "Error: Failed to back up existing directory at '${plugin_target}'" >&2
      exit 1
    fi
  fi

  if ! mv "${tmp_target}" "${plugin_target}"; then
    if [[ -n "${backup_target}" && -d "${backup_target}" ]]; then
      mv "${backup_target}" "${plugin_target}" 2>/dev/null || true
    fi
    rm -rf "${tmp_target}" 2>/dev/null || true
    echo "Error: Failed to copy runtime bundle to destination '${plugin_target}'" >&2
    exit 1
  fi

  if [[ -n "${backup_target}" && -d "${backup_target}" ]]; then
    rm -rf "${backup_target}"
  fi

  echo "Updated project bundle: ${plugin_target}"
  check_consumer_script_drift "${project_root}"
}

update_scanned_projects() {
  local scan_dir
  scan_dir="$(cd "$1" && pwd)"
  local staging_dir="$2"
  local updated_count=0
  local skipped_count=0

  while IFS= read -r plugin_path; do
    [[ -z "$plugin_path" ]] && continue
    local proj_root
    proj_root="$(dirname "$(dirname "$(dirname "$plugin_path")")")"
    if [[ -L "$plugin_path" ]]; then
      echo "Skipped symlinked project plugin: ${plugin_path} -> $(readlink "$plugin_path" || true)"
      check_consumer_script_drift "$proj_root"
      skipped_count=$((skipped_count + 1))
    elif [[ -d "${plugin_path}/.git" || -f "${plugin_path}/.git" ]]; then
      echo "Updating Git submodule in ${proj_root} from GitHub..."
      if git -C "$proj_root" submodule update --remote --merge .agents/plugins/agy-matt; then
        check_consumer_script_drift "$proj_root"
        updated_count=$((updated_count + 1))
      else
        echo "Warning: Failed to update submodule in ${proj_root}" >&2
        skipped_count=$((skipped_count + 1))
      fi
    else
      install_bundle_to_project "$proj_root" "${staging_dir}"
      updated_count=$((updated_count + 1))
    fi
  done < <(find "$scan_dir" -maxdepth 6 -name "agy-matt" -path "*/.agents/plugins/agy-matt" -not -path "*/.git/*" -not -path "*/node_modules/*" -not -path "*/.scratch/*" 2>/dev/null | sort)

  echo "Projects Scan Summary: ${updated_count} updated, ${skipped_count} skipped."
}

run_remote_install_main() {
  local target_dir=""
  local scan_root=""
  local has_explicit_target=false
  local repo="${DEFAULT_REPO}"
  local branch="${DEFAULT_BRANCH}"
  local base_url="${DEFAULT_BASE_URL}"
  local release_url_override="${AGY_MATT_RELEASE_URL:-}"
  local branch_url_override="${AGY_MATT_BRANCH_URL:-}"

  while [[ $# -gt 0 ]]; do
    case "$1" in
      -t|--target)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --target requires a directory argument." >&2
          exit 1
        fi
        target_dir="$2"
        has_explicit_target=true
        shift 2
        ;;
      -g|--global)
        echo "Error: Global installation ($1) is prohibited under workspace-scoped distribution." >&2
        echo "Install strictly into a project workspace (.agents/plugins/agy-matt) instead:" >&2
        echo "  ./scripts/install.sh                  # Install into ./.agents/plugins/agy-matt" >&2
        echo "  ./scripts/install.sh <dir>            # Install into <dir>/.agents/plugins/agy-matt" >&2
        echo "  ./scripts/install.sh --update-projects <workspace-root>" >&2
        echo "To remove legacy global artifacts, run: ./uninstall.sh --purge-global" >&2
        exit 1
        ;;
      --update-projects|--scan)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --update-projects requires a workspace root directory argument." >&2
          exit 1
        fi
        scan_root="$2"
        shift 2
        ;;
      -r|--repo)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --repo requires an owner/repo argument." >&2
          exit 1
        fi
        repo="$2"
        shift 2
        ;;
      -b|--branch)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --branch requires a branch name argument." >&2
          exit 1
        fi
        branch="$2"
        shift 2
        ;;
      --release-url)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --release-url requires a URL argument." >&2
          exit 1
        fi
        release_url_override="$2"
        shift 2
        ;;
      --branch-url)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --branch-url requires a URL argument." >&2
          exit 1
        fi
        branch_url_override="$2"
        shift 2
        ;;
      --base-url)
        if [[ -z "${2:-}" ]]; then
          echo "Error: --base-url requires a URL argument." >&2
          exit 1
        fi
        base_url="$2"
        shift 2
        ;;
      -h|--help)
        show_help
        exit 0
        ;;
      *)
        if [[ -z "$target_dir" ]]; then
          target_dir="$1"
          has_explicit_target=true
        else
          echo "Error: Unexpected argument '$1'. Run with --help for usage." >&2
          exit 1
        fi
        shift
        ;;
    esac
  done

  validate_repo_slug "${repo}"
  validate_branch_name "${branch}"
  validate_http_url "--base-url" "${base_url}"
  base_url="${base_url%/}"
  if [[ -n "${release_url_override}" ]]; then
    validate_http_url "--release-url" "${release_url_override}"
  fi
  if [[ -n "${branch_url_override}" ]]; then
    validate_http_url "--branch-url" "${branch_url_override}"
  fi

  local install_single_project=true
  if [[ "$has_explicit_target" == "false" && -n "$scan_root" ]]; then
    install_single_project=false
  fi

  local resolved_target=""
  if [[ "$install_single_project" == "true" ]]; then
    target_dir="${target_dir:-.}"
    if [[ "$target_dir" == *"/.agents/plugins/agy-matt" ]]; then
      target_dir="${target_dir%%/.agents/plugins/agy-matt}"
    elif [[ "$target_dir" == ".agents/plugins/agy-matt" ]]; then
      target_dir="."
    fi

    if [[ ! -d "$target_dir" ]]; then
      echo "Error: Target project directory '$target_dir' does not exist." >&2
      exit 1
    fi
    resolved_target="$(cd "$target_dir" && pwd)"
  fi

  if [[ -n "$scan_root" && ! -d "$scan_root" ]]; then
    echo "Error: Scan root directory '$scan_root' does not exist." >&2
    exit 1
  fi

  echo "============================================================"
  echo "agy-matt Remote Plugin Installer & Updater (ADR 0012)"
  if [[ -n "$resolved_target" ]]; then
    echo "Target Project:    ${resolved_target}"
    echo "Plugin Target:     ${resolved_target}/.agents/plugins/agy-matt"
  fi
  if [[ -n "$scan_root" ]]; then
    echo "Projects Scan:     $(cd "$scan_root" && pwd)"
  fi
  echo "============================================================"

  local downloader=""
  if command -v curl >/dev/null 2>&1; then
    downloader="curl"
  elif command -v wget >/dev/null 2>&1; then
    downloader="wget"
  else
    echo "Error: Neither curl nor wget was found. A network download client is required." >&2
    exit 1
  fi

  if ! command -v tar >/dev/null 2>&1; then
    echo "Error: tar is required to extract the plugin archive." >&2
    exit 1
  fi

  _INSTALL_TMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/agy-matt-install-XXXXXX")
  cleanup_install_tmp() {
    if [[ -n "${_INSTALL_TMP_DIR:-}" && -d "${_INSTALL_TMP_DIR}" ]]; then
      rm -rf "${_INSTALL_TMP_DIR}"
    fi
  }
  trap cleanup_install_tmp EXIT
  local tmp_dir="${_INSTALL_TMP_DIR}"

  local release_url="${release_url_override:-${base_url}/${repo}/releases/latest/download/agy-matt.tar.gz}"
  local branch_url="${branch_url_override:-${base_url}/${repo}/archive/refs/heads/${branch}.tar.gz}"

  local download_strategy=""
  local archive_file="${tmp_dir}/bundle.tar.gz"
  local staging_dir="${tmp_dir}/staging"
  mkdir -p "${staging_dir}"

  echo "Attempting download: ${release_url}"
  if fetch_url "${downloader}" "${release_url}" "${archive_file}" 2>/dev/null && [[ -s "${archive_file}" ]]; then
    download_strategy="release"
    echo "✓ Successfully downloaded official release tarball."
    tar -xzf "${archive_file}" -C "${staging_dir}"
  else
    echo "Release tarball unavailable; falling back to branch archive: ${branch_url}"
    local branch_archive="${tmp_dir}/branch.tar.gz"
    if fetch_url "${downloader}" "${branch_url}" "${branch_archive}" 2>/dev/null && [[ -s "${branch_archive}" ]]; then
      download_strategy="branch"
      echo "✓ Successfully downloaded branch source archive."
      local extract_tmp="${tmp_dir}/branch_extract"
      mkdir -p "${extract_tmp}"
      tar -xzf "${branch_archive}" -C "${extract_tmp}"
      local unpacked_root
      unpacked_root=$(find "${extract_tmp}" -mindepth 1 -maxdepth 1 -type d | head -n 1)
      stage_runtime_assets_from_dir "${unpacked_root}" "${staging_dir}"
    elif [[ -z "${release_url_override}" && -z "${branch_url_override}" ]]; then
      local extract_tmp="${tmp_dir}/gh_extract"
      mkdir -p "${extract_tmp}"
      if command -v gh >/dev/null 2>&1 && gh api "repos/${repo}/tarball/${branch}" > "${branch_archive}" 2>/dev/null && [[ -s "${branch_archive}" ]]; then
        download_strategy="gh-api"
        echo "✓ Successfully downloaded branch archive via authenticated GitHub CLI."
        tar -xzf "${branch_archive}" -C "${extract_tmp}"
        local unpacked_root
        unpacked_root=$(find "${extract_tmp}" -mindepth 1 -maxdepth 1 -type d | head -n 1)
        stage_runtime_assets_from_dir "${unpacked_root}" "${staging_dir}"
      elif command -v git >/dev/null 2>&1 && git clone --depth 1 --branch "${branch}" -- "${base_url}/${repo}.git" "${extract_tmp}/repo" >/dev/null 2>&1; then
        download_strategy="git-clone"
        echo "✓ Successfully cloned branch archive from GitHub."
        stage_runtime_assets_from_dir "${extract_tmp}/repo" "${staging_dir}"
      else
        echo "Error: Failed to download agy-matt archive from GitHub (release, branch, gh-api, and git-clone all failed)." >&2
        exit 1
      fi
    else
      echo "Error: Failed to download agy-matt archive via both release tarball and branch fallback." >&2
      exit 1
    fi
  fi

  sanitize_staged_bundle "${staging_dir}"

  local last_plugin_target=""
  if [[ -n "$resolved_target" ]]; then
    install_bundle_to_project "$resolved_target" "${staging_dir}"
    last_plugin_target="${resolved_target}/.agents/plugins/agy-matt"
  fi

  if [[ -n "$scan_root" ]]; then
    update_scanned_projects "$scan_root" "${staging_dir}"
  fi

  local summary_dest=""
  local summary_assets=""
  if [[ -n "$last_plugin_target" && -d "$last_plugin_target" ]]; then
    local skills_count agents_count rules_count
    skills_count=$(find "${last_plugin_target}/skills" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l | tr -d ' ')
    agents_count=$(find "${last_plugin_target}/agents" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l | tr -d ' ')
    rules_count=$(find "${last_plugin_target}/rules" -maxdepth 1 -name "*.md" 2>/dev/null | wc -l | tr -d ' ')
    summary_dest="${last_plugin_target}"
    summary_assets="${skills_count} Skills, ${agents_count} Subagents, ${rules_count} Rules"
  else
    summary_dest="${scan_root:-workspace}"
    summary_assets="Bundle synchronized from GitHub"
  fi

  echo "============================================================"
  echo "Installation Complete!"
  echo "Destination:   ${summary_dest}"
  echo "Strategy:      ${download_strategy}"
  echo "Assets:        ${summary_assets}"
  echo "Status:        SUCCESS"
  echo "============================================================"
}

if [[ "${AGY_MATT_LIB_ONLY:-0}" != "1" ]]; then
  run_remote_install_main "$@"
fi
