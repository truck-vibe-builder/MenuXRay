#!/usr/bin/env bash
# build-sh.sh - builds the installer for one user (.sh) of MenuXRay
#
#   ./packaging/build-sh.sh
#
# Output:  releases/menuxray-<version>-install.sh
# Installation for one user, without administrator rights. It uses the Python and GTK libraries of the computer.
#
# Options (environment variables):
#   KEEP_BUILD=1               keep build/ to look at the temporary files
#
# More details: packaging/RELEASES.txt

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
fi
set -euo pipefail
umask 022
cd "$(dirname "$(readlink -f "$0")")/.."     # the project root

PKG="menuxray"
SELF="$(basename "$0" .sh)"

# ---------------------------------------------------------------- helpers
info() { printf '\033[1m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[33mwarning:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[31merror:\033[0m %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "'$1' is required. Install it with: sudo apt install $2"; }

# ---------------------------------------------------------------- what is being built
# The version, the application ID and the project URL are read from menuxray.py.
read_const() { sed -n "s/^$1 = \"\\(.*\\)\"\$/\\1/p" menuxray.py | head -n 1; }

VERSION="$(read_const APP_VERSION)"
APP_ID="$(read_const APP_ID)"
URL="$(read_const GITHUB_URL)"
[ -n "$VERSION" ] && [ -n "$APP_ID" ] && [ -n "$URL" ] \
    || die "could not read APP_VERSION, APP_ID and GITHUB_URL from menuxray.py"
URL="${URL%/}"

for f in menuxray.py scanner.py i18n.py launcher_dialog.py style.css assets/menuxray.svg LICENSE; do
    [ -f "$f" ] || die "$f is missing (run this script from a complete copy of the project)"
done

RELEASES_DIR="releases"
WORK="build/$SELF"
rm -rf "$WORK"
mkdir -p "$WORK" "$RELEASES_DIR"
cleanup() { if [ "${KEEP_BUILD:-0}" != "1" ]; then rm -rf "$WORK"; fi; }
trap cleanup EXIT

# Compiles po/<lang>.po into <dest>/<lang>/LC_MESSAGES/menuxray.mo. It uses msgfmt or pybabel
# when one of them is installed, and the .mo files that are already in locale/ otherwise.
compile_catalogues() {
    local dest="$1" po lang out
    for po in po/*.po; do
        [ -e "$po" ] || continue
        lang="$(basename "$po" .po)"
        out="$dest/$lang/LC_MESSAGES/$PKG.mo"
        mkdir -p "$(dirname "$out")"
        if command -v msgfmt >/dev/null 2>&1; then
            msgfmt -o "$out" "$po"
        elif command -v pybabel >/dev/null 2>&1; then
            pybabel compile -D "$PKG" -l "$lang" -i "$po" -o "$out" >/dev/null 2>&1
        elif [ -f "locale/$lang/LC_MESSAGES/$PKG.mo" ]; then
            cp "locale/$lang/LC_MESSAGES/$PKG.mo" "$out"
        else
            warn "no catalogue for $lang (install gettext or python3-babel)"
            continue
        fi
        chmod 644 "$out"
    done
}

# ================================================================ the installer (a shell script + the files)
# installer_text prints the installer script; the program files are appended after its last line.
installer_text() {
cat <<'INSTALLER_TEXT_END'
#!/bin/sh
# MenuXRay @VERSION@ - installer for ONE user (no administrator rights needed).
#
#   sh <this file>               install, or update an existing installation
#   sh <this file> --uninstall   remove MenuXRay
#   sh <this file> --help
#
# This file is a shell script followed by the program files (a compressed archive).

set -eu

NAME="menuxray"
VERSION="@VERSION@"
APP_ID="@APP_ID@"
PAYLOAD_SHA256="@PAYLOAD_SHA256@"

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$DATA_HOME/$NAME"
LAUNCHER="$BIN_DIR/$NAME"
DESKTOP_FILE="$DATA_HOME/applications/$APP_ID.desktop"
ICON_FILE="$DATA_HOME/icons/hicolor/scalable/apps/$NAME.svg"
MARK="# MenuXRay launcher"

say()  { printf '%s\n' "$*"; }
fail() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<EOT
MenuXRay $VERSION installer

  sh $(basename "$0")              install for your user, or update an existing installation
  sh $(basename "$0") --uninstall  remove it
  sh $(basename "$0") --no-check   install without checking the requirements
  sh $(basename "$0") --help       show this text

Files are placed in:
  $APP_DIR
  $LAUNCHER
  $DESKTOP_FILE
  $ICON_FILE
EOT
}

refresh_caches() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q "$DATA_HOME/applications" 2>/dev/null || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1 && [ -f "$DATA_HOME/icons/hicolor/index.theme" ]; then
        gtk-update-icon-cache -q -t -f "$DATA_HOME/icons/hicolor" 2>/dev/null || true
    fi
}

missing_deps() {
    cat >&2 <<EOT
error: MenuXRay needs Python 3, PyGObject and GTK 3, and they were not found on this computer.

  Debian, Ubuntu:  sudo apt install python3-gi gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 gir1.2-pango-1.0 librsvg2-common
  Fedora:          sudo dnf install python3-gobject gtk3
  Arch:            sudo pacman -S python-gobject gtk3

Install them and run this installer again. (--no-check skips this test.)
EOT
    exit 1
}

check_requirements() {
    command -v python3 >/dev/null 2>&1 || missing_deps
    python3 - >/dev/null 2>&1 <<'PY' || missing_deps
import gi
for name, version in (("Gtk", "3.0"), ("Gdk", "3.0"), ("GdkPixbuf", "2.0"), ("Pango", "1.0")):
    gi.require_version(name, version)
PY
}

write_launcher() {
    printf '#!/bin/sh\n%s\nexec python3 "%s/menuxray.py" "$@"\n' "$MARK" "$APP_DIR" > "$LAUNCHER"
    chmod 755 "$LAUNCHER"
}

# The icon is given by its full path: that works whatever the icon theme and its caches of this user contain
write_desktop() {
    cat > "$DESKTOP_FILE" <<EOT
[Desktop Entry]
Type=Application
Version=1.0
Name=MenuXRay
GenericName=Application Menu Inspector
GenericName[pt_PT]=Inspetor do menu de aplicações
Comment=See what every entry in your application menu is, where it lives and whether it still works
Comment[pt_PT]=Veja o que é cada entrada do menu de aplicações, onde está e se ainda funciona
Exec="$LAUNCHER"
TryExec=$LAUNCHER
Icon=$ICON_FILE
Terminal=false
Categories=System;Utility;GTK;
Keywords=menu;launcher;desktop entry;shortcuts;applications;flatpak;snap;appimage;orphan;
Keywords[pt_PT]=menu;lançador;atalhos;aplicações;flatpak;snap;appimage;órfã;
StartupNotify=true
StartupWMClass=$APP_ID
EOT
}

uninstall_app() {
    if [ ! -d "$APP_DIR" ] && [ ! -f "$DESKTOP_FILE" ]; then
        say "MenuXRay is not installed for this user."
        return 0
    fi
    rm -rf "$APP_DIR"
    # only remove the command if it is ours
    if [ -f "$LAUNCHER" ] && grep -q "$MARK" "$LAUNCHER"; then rm -f "$LAUNCHER"; fi
    rm -f "$DESKTOP_FILE" "$ICON_FILE"
    refresh_caches
    say "MenuXRay was removed."
    say "Your own launchers in $DATA_HOME/applications were not touched."
}

install_app() {
    [ -f "$0" ] || fail "run the installer from a file (sh menuxray-...-install.sh), not through a pipe."
    start="$(grep -a -n '^__ARCHIVE_BELOW__$' "$0" | head -n 1 | cut -d: -f1)"
    [ -n "$start" ] || fail "the installer is damaged: its program files are missing. Download it again."
    start=$((start + 1))

    say "Checking the installer..."
    sum="$(tail -n +"$start" "$0" | sha256sum | cut -d' ' -f1)"
    [ "$sum" = "$PAYLOAD_SHA256" ] || fail "the installer is damaged (its checksum does not match). Download it again."

    if [ "$check" = 1 ]; then check_requirements; fi

    TMP="$(mktemp -d)"
    trap 'rm -rf "$TMP"' EXIT
    tail -n +"$start" "$0" | tar -xzf - -C "$TMP"
    [ -d "$TMP/app" ] && [ -f "$TMP/$NAME.svg" ] || fail "the installer is damaged. Download it again."

    # never overwrite a command that someone else put there
    if [ -e "$LAUNCHER" ] && ! grep -q "$MARK" "$LAUNCHER" 2>/dev/null; then
        fail "$LAUNCHER already exists and was not created by this installer. Move it away and run the installer again."
    fi

    if [ -d "$APP_DIR" ]; then
        old="$(cat "$APP_DIR/VERSION" 2>/dev/null || echo "an earlier version")"
        say "Replacing MenuXRay $old with $VERSION..."
    else
        say "Installing MenuXRay $VERSION for $(id -un)..."
    fi

    rm -rf "$APP_DIR"
    mkdir -p "$(dirname "$APP_DIR")" "$BIN_DIR" "$(dirname "$DESKTOP_FILE")" "$(dirname "$ICON_FILE")"
    mv "$TMP/app" "$APP_DIR"
    cp "$TMP/$NAME.svg" "$ICON_FILE"
    write_launcher
    write_desktop
    refresh_caches

    say ""
    say "MenuXRay $VERSION is installed."
    say "  Start it from your applications menu, or run: $NAME"
    say "  Program:  $APP_DIR"
    say "  Command:  $LAUNCHER"
    case ":$PATH:" in
        *":$BIN_DIR:"*) ;;
        *) say ""
           say "Note: $BIN_DIR is not in your PATH, so the command '$NAME' only works in a terminal once it is."
           say "The menu entry works anyway." ;;
    esac
    say ""
    say "To remove it:  sh $(basename "$0") --uninstall"
}

action=install
check=1
for arg in "$@"; do
    case "$arg" in
        --uninstall|--remove) action=uninstall ;;
        --no-check)           check=0 ;;
        --version)            say "MenuXRay installer $VERSION"; exit 0 ;;
        -h|--help)            usage; exit 0 ;;
        *) printf 'Unknown option: %s\n\n' "$arg" >&2; usage >&2; exit 2 ;;
    esac
done

[ "$(id -u)" -ne 0 ] || fail "run this installer as your normal user, not as root: it installs for one user only."

if [ "$action" = "uninstall" ]; then uninstall_app; else install_app; fi
exit 0
__ARCHIVE_BELOW__
INSTALLER_TEXT_END
}

# make_installer   (uses $WORK/payload.tar.gz, writes $OUT)
make_installer() {
    local sum
    sum="$(sha256sum "$WORK/payload.tar.gz" | cut -d' ' -f1)"
    installer_text | sed \
        -e "s|@VERSION@|$VERSION|g" \
        -e "s|@APP_ID@|$APP_ID|g" \
        -e "s|@PAYLOAD_SHA256@|$sum|g" > "$OUT"
    cat "$WORK/payload.tar.gz" >> "$OUT"
    chmod 755 "$OUT"
}

need tar tar
need sha256sum coreutils
need gzip gzip

# ================================================================ the files that will be installed
info "Collecting the program files"
PAY="$WORK/payload"
mkdir -p "$PAY/app"
for f in menuxray.py scanner.py i18n.py launcher_dialog.py style.css assets/menuxray.svg; do
    install -Dm644 "$f" "$PAY/app/$f"
done
install -Dm644 assets/menuxray.svg "$PAY/menuxray.svg"
compile_catalogues "$PAY/app/locale"
printf '%s\n' "$VERSION" > "$PAY/app/VERSION"

tar --owner=0 --group=0 --numeric-owner --sort=name -czf "$WORK/payload.tar.gz" -C "$PAY" .

# ================================================================ the installer
OUT="$RELEASES_DIR/menuxray-${VERSION}-install.sh"
info "Building $OUT"
make_installer

echo
info "Done: $OUT ($(du -h "$OUT" | cut -f1))"
echo "    Install:   sh $OUT"
echo "    Remove:    sh $OUT --uninstall"
