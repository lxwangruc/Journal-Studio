#!/bin/sh
set -eu
mkdir -p dist linux/DEBIAN linux/usr/share/journal-studio linux/usr/share/applications linux/usr/share/icons/hicolor/scalable/apps linux/usr/bin
cp -r assets studio.py linux/usr/share/journal-studio/
mkdir -p linux/usr/share/journal-studio/printing
cp printing/*.py linux/usr/share/journal-studio/printing/
cat >linux/DEBIAN/control <<'END'
Package: journal-studio
Version: 0.10.0~dev1
Architecture: all
Maintainer: lxwangruc <39386497+lxwangruc@users.noreply.github.com>
Homepage: https://github.com/lxwangruc/Journal-Studio
Bugs: https://github.com/lxwangruc/Journal-Studio/issues
Depends: python3 (>= 3.9), cups-client
Recommends: fonts-noto-cjk, chromium | firefox | firefox-esr
Description: Local journal layout and printing utility
END
cat >linux/usr/bin/journal-studio <<'END'
#!/bin/sh
exec /usr/bin/python3 /usr/share/journal-studio/studio.py
END
chmod 755 linux/usr/bin/journal-studio
cat >linux/usr/share/applications/journal-studio.desktop <<'END'
[Desktop Entry]
Type=Application
Name=Journal Studio
Exec=journal-studio
Icon=journal-studio
Categories=Graphics;Office;
Terminal=false
END
cat >linux/usr/share/icons/hicolor/scalable/apps/journal-studio.svg <<'END'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#285444"/><rect x="13" y="10" width="38" height="44" rx="4" fill="#fffae8"/><path d="M21 10V54M27 26H44M27 33H44M27 40H39" stroke="#285444" stroke-width="2"/><path d="M35 10V22L39 18L43 22V10" fill="#b95737"/></svg>
END
dpkg-deb --root-owner-group --build linux dist/Journal-Studio-0.10-dev-Linux.deb
if command -v makensis >/dev/null && test -f ../win/pythonw.exe; then makensis setup.nsi; fi
