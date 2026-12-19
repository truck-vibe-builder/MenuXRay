#!/usr/bin/env bash
# build-deb.sh - builds the installer package (.deb) of MenuXRay
#
#   ./packaging/build-deb.sh
#
# Output:  releases/menuxray_<version>_all.deb
# Installation for every user of the computer. It uses the Python and GTK libraries of the system.
#
# Options (environment variables):
#   MAINTAINER="Name <mail>"   who is shown as the maintainer of the package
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

# ================================================================ settings you may want to edit
SYNOPSIS="X-ray for your application menu"

# "What's new" shown by software centres and written in the package changelog.
# Plain text only: do not use the characters  &  <  >
RELEASE_NOTES=(
    "First public release."
    "Shows the file, command, icon, owning package and the reason why each menu entry is shown or hidden."
    "Finds orphan entries, hidden entries and entries meant for other desktop environments."
    "Hides or shows entries and creates launchers in your own folder, always in a reversible way."
)

# ================================================================ maintainer, dates and texts
need dpkg-deb dpkg
need gzip gzip

# Who is the maintainer? The environment wins, then your git identity, then a placeholder.
if [ -z "${MAINTAINER:-}" ]; then
    git_name="$(git config user.name 2>/dev/null || true)"
    git_mail="$(git config user.email 2>/dev/null || true)"
    if [ -n "$git_name" ] && [ -n "$git_mail" ]; then
        MAINTAINER="$git_name <$git_mail>"
    else
        MAINTAINER="MenuXRay contributors <noreply@example.invalid>"
        warn "using a placeholder maintainer. Set your own with: MAINTAINER=\"Name <mail>\" $0"
    fi
fi
case "$MAINTAINER" in
    *"<"*"@"*">") ;;
    *) die "MAINTAINER must look like: Name <mail@example.org>" ;;
esac

COPYRIGHT_LINE="$(sed -n 's/^Copyright (c) //p' LICENSE | head -n 1)"
[ -n "$COPYRIGHT_LINE" ] || die "LICENSE must contain a line like: Copyright (c) 2026 Your Name"

DEVELOPER_ID="${APP_ID%.*}"
RELEASE_DATE="${RELEASE_DATE:-$(date +%F)}"
CHANGELOG_DATE="$(LC_ALL=C date -R -d "$RELEASE_DATE")"
MAN_DATE="$(LC_ALL=C date -d "$RELEASE_DATE" '+%B %Y')"

RELEASE_ITEMS=""     # <li> lines for the software-centre data
CHANGELOG_ITEMS=""   # "  * ..." lines for the Debian changelog
for note in "${RELEASE_NOTES[@]}"; do
    RELEASE_ITEMS+="          <li>${note}</li>"$'\n'
    CHANGELOG_ITEMS+="  * ${note}"$'\n'
done

# ================================================================ menu entry, software-centre data and manual page
# Each function writes its file to the path given as argument.

# The menu entry, with Portuguese for pt_PT systems
write_desktop() {
cat > "$1" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=MenuXRay
GenericName=Application Menu Inspector
GenericName[pt_PT]=Inspetor do menu de aplicações
Comment=See what every entry in your application menu is, where it lives and whether it still works
Comment[pt_PT]=Veja o que é cada entrada do menu de aplicações, onde está e se ainda funciona
Exec=$PKG
TryExec=$PKG
Icon=$PKG
Terminal=false
Categories=System;Utility;GTK;
Keywords=menu;launcher;desktop entry;shortcuts;applications;flatpak;snap;appimage;orphan;
Keywords[pt_PT]=menu;lançador;atalhos;aplicações;flatpak;snap;appimage;órfã;
StartupNotify=true
StartupWMClass=$APP_ID
EOF
}

# What GNOME Software, App Center and KDE Discover show when the package is opened (AppStream)
# This is what GNOME Software, App Center and KDE Discover show when the package is opened.
SCREENSHOT=""
if [ -f docs/screenshots/main.png ] && [ "${URL#https://github.com/}" != "$URL" ]; then
    RAW="https://raw.githubusercontent.com/${URL#https://github.com/}/main/docs/screenshots/main.png"
    SCREENSHOT="  <screenshots>
    <screenshot type=\"default\">
      <caption>Every menu entry as a card, grouped into System and User</caption>
      <caption xml:lang=\"pt_PT\">Cada entrada do menu como um cartão, agrupada em Sistema e Utilizador</caption>
      <image type=\"source\">$RAW</image>
    </screenshot>
  </screenshots>
"
fi


write_metainfo() {
cat > "$1" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<component type="desktop-application">
  <id>$APP_ID</id>
  <metadata_license>CC0-1.0</metadata_license>
  <project_license>MIT</project_license>

  <name>MenuXRay</name>
  <summary>An X-ray for your application menu</summary>
  <summary xml:lang="pt_PT">Uma radiografia ao menu de aplicações</summary>
  <developer id="$DEVELOPER_ID">
    <name>MenuXRay contributors</name>
  </developer>

  <description>
    <p>MenuXRay shows what every entry in your application menu is, where its files are and whether it still works.</p>
    <p xml:lang="pt_PT">O MenuXRay mostra o que é cada entrada do menu de aplicações, onde estão os ficheiros e se ainda funciona.</p>
    <p>It reads the launchers of the system, of your own folder, of Flatpak, Snap and AppImage, and for each one it shows the file, the command, the icon, the package that owns it and the reason why it is, or is not, shown in your menu.</p>
    <p xml:lang="pt_PT">Lê os lançadores do sistema, da sua própria pasta, do Flatpak, do Snap e do AppImage e, para cada um, mostra o ficheiro, o comando, o ícone, o pacote a que pertence e a razão pela qual aparece, ou não, no menu.</p>
    <p>Main features:</p>
    <p xml:lang="pt_PT">Principais funcionalidades:</p>
    <ul>
      <li>Finds orphan entries whose program no longer exists</li>
      <li xml:lang="pt_PT">Encontra entradas órfãs cujo programa já não existe</li>
      <li>Explains hidden entries and entries meant for other desktop environments</li>
      <li xml:lang="pt_PT">Explica as entradas escondidas e as pensadas para outros ambientes de trabalho</li>
      <li>Shows which file overrides which when the same entry exists twice</li>
      <li xml:lang="pt_PT">Mostra que ficheiro substitui qual quando a mesma entrada existe duas vezes</li>
      <li>Hides or shows entries safely, without touching system files</li>
      <li xml:lang="pt_PT">Esconde ou mostra entradas em segurança, sem tocar nos ficheiros do sistema</li>
      <li>Creates launchers in your own folder, with an icon picker</li>
      <li xml:lang="pt_PT">Cria lançadores na sua própria pasta, com seletor de ícone</li>
      <li>Clean card-based interface that looks the same on GNOME, XFCE and LXQt</li>
      <li xml:lang="pt_PT">Interface limpa em cartões, igual no GNOME, no XFCE e no LXQt</li>
    </ul>
  </description>

  <launchable type="desktop-id">$APP_ID.desktop</launchable>
  <icon type="stock">$PKG</icon>
  <provides>
    <binary>$PKG</binary>
  </provides>

  <categories>
    <category>System</category>
    <category>Utility</category>
  </categories>

  <keywords>
    <keyword>menu</keyword>
    <keyword xml:lang="pt_PT">menu</keyword>
    <keyword>launcher</keyword>
    <keyword xml:lang="pt_PT">lançador</keyword>
    <keyword>shortcuts</keyword>
    <keyword xml:lang="pt_PT">atalhos</keyword>
    <keyword>applications</keyword>
    <keyword xml:lang="pt_PT">aplicações</keyword>
    <keyword>desktop entry</keyword>
    <keyword>flatpak</keyword>
    <keyword>snap</keyword>
    <keyword>appimage</keyword>
    <keyword>orphan</keyword>
    <keyword xml:lang="pt_PT">órfã</keyword>
  </keywords>

  <branding>
    <color type="primary" scheme_preference="light">#ffa94d</color>
    <color type="primary" scheme_preference="dark">#a8420a</color>
  </branding>

  <url type="homepage">$URL</url>
  <url type="bugtracker">$URL/issues</url>
  <url type="vcs-browser">$URL</url>

  <content_rating type="oars-1.1"/>
${SCREENSHOT}
  <releases>
    <release version="$VERSION" date="$RELEASE_DATE">
      <description>
        <ul>
${RELEASE_ITEMS}        </ul>
      </description>
    </release>
  </releases>
</component>
EOF
}

write_manpage() {
cat > "$1" <<EOF
.TH MENUXRAY 1 "$MAN_DATE" "MenuXRay $VERSION" "User Commands"
.SH NAME
menuxray \\- an X-ray for your application menu
.SH SYNOPSIS
.B menuxray
[\\fIOPTION\\fR]...
.SH DESCRIPTION
.B MenuXRay
shows what every entry in your application menu is, where its files are and
whether it still works. It reads the \\fI.desktop\\fR launchers of the system,
of the user, of Flatpak and of Snap, detects orphan and hidden entries, and
lets you hide or show entries and create launchers in your own folder.
.PP
Everything the program writes goes to \\fI~/.local/share/applications\\fR. The
system folders are only read.
.SH OPTIONS
.TP
.B \\-\\-system\\-theme
Use the GTK theme of the desktop instead of the built-in Adwaita theme.
.TP
.B \\-\\-dark
Force the dark theme.
.TP
.B \\-\\-light
Force the light theme.
.TP
.B \\-\\-version
Show the version and exit.
.TP
.BR \\-h ", " \\-\\-help
Show a short help message and exit.
.SH FILES
.TP
.I ~/.local/share/applications
Where hidden entries (overrides) and new launchers are written.
.TP
.I /usr/share/applications
System launchers (read only).
.SH BUGS
Report problems at $URL/issues
.SH COPYRIGHT
MIT License. See /usr/share/doc/$PKG/copyright.
EOF
}

# ================================================================ package settings
DEB_NAME="menuxray"
DEB_ARCH="all"
# packages with these names were only used while testing: this one replaces them
CONFLICTS="menuxray-system, menuxray-standalone"
DEPENDS="python3 (>= 3.8), python3-gi, gir1.2-gtk-3.0, gir1.2-gdkpixbuf-2.0, gir1.2-pango-1.0"
RECOMMENDS="librsvg2-common, adwaita-icon-theme"
SUGGESTS="x-terminal-emulator"

STAGE="$WORK/${DEB_NAME}_${VERSION}_${DEB_ARCH}"
mkdir -p "$STAGE/DEBIAN"

# ================================================================ the program
info "Copying the program"
SHARE="$STAGE/usr/share/$PKG"
for f in menuxray.py scanner.py i18n.py launcher_dialog.py style.css; do
    install -Dm644 "$f" "$SHARE/$f"
done
install -Dm644 assets/menuxray.svg "$STAGE/usr/share/icons/hicolor/scalable/apps/$PKG.svg"

# Debian wants /usr/bin/python3 instead of "env", and scripts with a shebang must be executable
for py in "$SHARE"/*.py; do
    sed -i '1s|^#!/usr/bin/env python3$|#!/usr/bin/python3|' "$py"
    if [ "$(head -c 2 "$py")" = "#!" ]; then chmod 755 "$py"; fi
done

# The command
mkdir -p "$STAGE/usr/bin"
cat > "$STAGE/usr/bin/$PKG" <<EOF
#!/bin/sh
exec python3 /usr/share/$PKG/menuxray.py "\$@"
EOF
chmod 755 "$STAGE/usr/bin/$PKG"

compile_catalogues "$STAGE/usr/share/locale"

# ================================================================ menu entry, software-centre data, manual page
info "Writing the menu entry and the software-centre data"
mkdir -p "$STAGE/usr/share/applications" "$STAGE/usr/share/metainfo" "$STAGE/usr/share/man/man1"
write_desktop  "$STAGE/usr/share/applications/$APP_ID.desktop"
write_metainfo "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml"
write_manpage  "$STAGE/usr/share/man/man1/$PKG.1"

# ================================================================ maintainer scripts
cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e

case "$1" in
    configure)
        # Pre-compile the Python files, so the first start is not slower
        if command -v py3compile >/dev/null 2>&1; then
            py3compile -p @DEB_NAME@ /usr/share/menuxray || true
        fi
        ;;
esac

exit 0
EOF
cat > "$STAGE/DEBIAN/prerm" <<'EOF'
#!/bin/sh
set -e

case "$1" in
    remove|upgrade|deconfigure)
        if command -v py3clean >/dev/null 2>&1; then
            py3clean -p @DEB_NAME@ || true
        fi
        ;;
esac

exit 0
EOF
sed -i "s/@DEB_NAME@/$DEB_NAME/" "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm"
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm"

# ================================================================ documentation and copyright
DOC="$STAGE/usr/share/doc/$DEB_NAME"
mkdir -p "$DOC"
[ -f README.md ] && install -m644 README.md "$DOC/README.md"

{
    echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
    echo "Upstream-Name: MenuXRay"
    echo "Source: $URL"
    echo
    echo "Files: *"
    echo "Copyright: $COPYRIGHT_LINE"
    echo "License: MIT"
    echo
    echo "License: MIT"
    awk '/^Permission is hereby granted/ { on = 1 } on { if ($0 == "") print " ."; else print " " $0 }' LICENSE
} > "$DOC/copyright"
chmod 644 "$DOC/copyright"

cat > "$DOC/changelog" <<EOF
$DEB_NAME ($VERSION) unstable; urgency=low

${CHANGELOG_ITEMS}
 -- $MAINTAINER  $CHANGELOG_DATE
EOF
gzip -9n "$DOC/changelog" "$STAGE/usr/share/man/man1/$PKG.1"
[ -f "$DOC/README.md" ] && gzip -9n "$DOC/README.md"

# ================================================================ DEBIAN/control and md5sums
info "Writing the control files"
find "$STAGE" -type d -exec chmod 755 {} +
INSTALLED_SIZE="$(du -sk --exclude=DEBIAN "$STAGE" | cut -f1)"

opt() { if [ -n "$2" ]; then printf '%s: %s\n' "$1" "$2"; fi; }
{
    echo "Package: $DEB_NAME"
    echo "Version: $VERSION"
    echo "Architecture: $DEB_ARCH"
    echo "Maintainer: $MAINTAINER"
    echo "Section: utils"
    echo "Priority: optional"
    echo "Installed-Size: $INSTALLED_SIZE"
    echo "Depends: $DEPENDS"
    opt Recommends "$RECOMMENDS"
    opt Suggests "$SUGGESTS"
    echo "Conflicts: $CONFLICTS"
    echo "Replaces: $CONFLICTS"
    echo "Homepage: $URL"
    echo "Bugs: $URL/issues"
    echo "Vcs-Browser: $URL"
    echo "Vcs-Git: $URL.git"
    echo "Description: $SYNOPSIS"
    cat <<'EOT'
 MenuXRay shows what every entry in your application menu is, where its
 files are and whether it still works.
 .
 It reads the launchers of the system, of your own folder, of Flatpak, Snap
 and AppImage and, for each one, shows the file, the command, the icon, the
 package that owns it and the reason why it is, or is not, shown in your
 menu.
 .
 Main features:
  * finds orphan entries whose program no longer exists;
  * explains hidden entries and entries meant for other desktops;
  * shows which file overrides which when the same entry exists twice;
  * hides or shows entries safely, without touching system files;
  * creates launchers in your own folder, with an icon picker;
  * clean card-based interface that looks the same on GNOME, XFCE and LXQt.
EOT
} > "$STAGE/DEBIAN/control"
chmod 644 "$STAGE/DEBIAN/control"

( cd "$STAGE" && find . -type f ! -path './DEBIAN/*' -printf '%P\0' | LC_ALL=C sort -z | xargs -0 md5sum ) \
    > "$STAGE/DEBIAN/md5sums"
chmod 644 "$STAGE/DEBIAN/md5sums"

# ================================================================ build and check
DEB="$RELEASES_DIR/${DEB_NAME}_${VERSION}_${DEB_ARCH}.deb"
info "Building $DEB"
rm -f "$DEB"
dpkg-deb --root-owner-group -Zxz --build "$STAGE" "$DEB" >/dev/null

# Optional checks: they run only if the tools are installed. They run at the lowest priority and
# are stopped after CHECK_TIMEOUT seconds, so a check can never freeze the computer.
CHECK_TIMEOUT="${CHECK_TIMEOUT:-300}"
check() {
    local label="$1" status=0; shift
    if ! command -v "$1" >/dev/null 2>&1; then
        echo "  - $label: skipped ($1 is not installed)"
        return 0
    fi
    timeout "$CHECK_TIMEOUT" nice -n 19 "$@" >"$WORK/check.log" 2>&1 || status=$?
    if [ "$status" -eq 0 ]; then
        echo "  ok $label"
    elif [ "$status" -eq 124 ]; then
        echo "  !! $label was stopped after ${CHECK_TIMEOUT}s (raise CHECK_TIMEOUT to give it more time)"
    else
        echo "  !! $label reported problems:"
        sed 's/^/       /' "$WORK/check.log"
    fi
}
info "Checking the package"
check "XML is well-formed"   xmllint --noout "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml"
check "menu entry"           desktop-file-validate "$STAGE/usr/share/applications/$APP_ID.desktop"
check "software-centre data" appstreamcli validate --no-net "$STAGE/usr/share/metainfo/$APP_ID.metainfo.xml"
check "package (lintian)"    lintian --fail-on error "$DEB"

echo
info "Done: $DEB ($(du -h "$DEB" | cut -f1))"
echo "    Install:   sudo apt install ./$DEB"
echo "    Remove:    sudo apt remove $DEB_NAME"
