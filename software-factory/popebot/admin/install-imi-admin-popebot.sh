#!/usr/bin/env bash
set -Eeuo pipefail

[[ "$EUID" -eq 0 ]] || { echo "Run this installer with sudo/root" >&2; exit 1; }

WRAPPER="/usr/local/sbin/imi-admin"
HELPER_SRC="/home/imi-runner/imi-runtime/software-factory/bridge/imi-admin-popebot.sh"
HELPER_DIR="/usr/local/lib/imi-admin"
HELPER_DST="$HELPER_DIR/popebot.sh"
MARKER="# IMI_FACTORY_POPEBOT_COMMANDS_V1"
BACKUP="$WRAPPER.pre-popebot-$(date -u +%Y%m%dT%H%M%SZ)"

[[ -f "$WRAPPER" && -x "$WRAPPER" ]] || { echo "Existing imi-admin wrapper not found" >&2; exit 2; }
[[ -s "$HELPER_SRC" ]] || { echo "Popebot admin helper not staged at $HELPER_SRC" >&2; exit 2; }
[[ "$(stat -c '%U:%G' "$WRAPPER")" == "root:root" ]] || { echo "Unexpected imi-admin owner; aborting" >&2; exit 2; }
[[ "$(head -n1 "$WRAPPER")" == '#!'* ]] || { echo "imi-admin is not a readable shell script; aborting" >&2; exit 2; }

install -d -o root -g root -m 755 "$HELPER_DIR"
install -o root -g root -m 750 "$HELPER_SRC" "$HELPER_DST"
cp -a "$WRAPPER" "$BACKUP"

python3 - "$WRAPPER" "$MARKER" <<'PY'
import pathlib, re, sys
path=pathlib.Path(sys.argv[1])
marker=sys.argv[2]
text=path.read_text()
if marker in text:
    print("imi-admin Popebot commands already installed")
    raise SystemExit(0)

lines=text.splitlines()
# Locate the actual default branch by its body, not by searching backward
# from the earlier argument-count guard (which has the same denial message).
candidates=[]
for i,line in enumerate(lines):
    if not re.match(r"^\\s*\\*\\)\\s*$", line):
        continue
    end=next((j for j in range(i+1,len(lines)) if re.match(r"^\\s*esac\\b",lines[j])),len(lines))
    if any("Command not allowed" in x for x in lines[i+1:end]):
        candidates.append((i,end))
if len(candidates)!=1:
    raise SystemExit("Cannot uniquely identify imi-admin default-deny branch; no changes made")
default_idx,case_end=candidates[0]
case_idx=next((i for i in range(default_idx-1,-1,-1) if re.search(r"^\\s*case\\b",lines[i])),None)
if case_idx is None or not re.search(r"\\$1|\\$\\{1",lines[case_idx]):
    raise SystemExit("Cannot verify imi-admin command dispatch variable; no changes made")
if any(re.match(r"^\\s*esac\\b",lines[j]) for j in range(case_idx+1,default_idx)):
    raise SystemExit("Invalid case/default branch structure; no changes made")

insert=[
    "  "+marker,
    "  popebot-status)",
    "    exec /usr/local/lib/imi-admin/popebot.sh status",
    "    ;;",
    "  popebot-deploy)",
    "    exec /usr/local/lib/imi-admin/popebot.sh deploy",
    "    ;;",
    "  popebot-restart)",
    "    exec /usr/local/lib/imi-admin/popebot.sh restart",
    "    ;;",
]
lines[default_idx:default_idx]=insert
tmp=path.with_suffix(".new")
tmp.write_text("\\n".join(lines)+"\\n")
tmp.chmod(path.stat().st_mode & 0o777)
tmp.replace(path)
print("Added three fixed Popebot operations before the existing default-deny branch")
PY

chown root:root "$WRAPPER"
chmod 750 "$WRAPPER"
bash -n "$WRAPPER"
bash -n "$HELPER_DST"
echo "imi-admin wrapper backup: $BACKUP"
echo "imi-admin Popebot extension installed"
