<p align="center">
  <img src="menuxray.svg" width="160" alt="MenuXRay icon">
</p>

<h1 align="center">MenuXRay icon</h1>

An orange rounded square holding a menu card with three status dots, seen through a magnifying glass
marked with an **X**.

## File

| File | Description |
|---|---|
| [`menuxray.svg`](menuxray.svg) | The only icon file: scalable, hand-written SVG |

One scalable SVG is all the app needs. Desktops pick the size they want from it, so there are no PNG
copies to keep in sync.

> [!NOTE]
> The root `<svg>` element sits at the very top of the file and the description comment lives inside it.
> Some image libraries recognise an SVG only from its first bytes, and a long comment before `<svg>` can break that.

## Design

- **Original artwork**, drawn by hand in SVG specifically for MenuXRay.
- **Inspired only by the *style* of the [Papirus](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme)
  icon theme**: 64×64 grid, rounded square, flat colours, a darker lower band and a simple glyph.
  Nothing was copied from Papirus or from any other icon theme, so Papirus' license (GPL-3.0) does not apply
  to this icon.
- The three dots mirror the app's status colours: green = active, amber = not shown in the menu, red = orphan.

### Palette

| Role | Hex |
|---|---|
| Background gradient (top → bottom) | `#ffa94d` → `#f0690f` |
| Lens ring and handle | `#6b2d0a` |
| Lens glass | `#fff1e3` |
| X mark | `#e8590c` |
| Menu card | `#ffffff` |
| Menu text lines | `#d5cbc3` |
| Status dots | `#2ec27e`, `#e5a50a`, `#e01b24` |

## Third-party components

None. The icon is plain SVG written by hand: no libraries, tools, fonts, embedded images or online
services are needed to use or edit it. Any text editor or SVG editor (for example Inkscape) can open it.

## Use

When run from a checkout, `menuxray.py` loads this file for its window icon and for the About dialog.

To install it system-wide (for a launcher or menu entry):

```bash
mkdir -p ~/.local/share/icons/hicolor/scalable/apps
cp menuxray.svg ~/.local/share/icons/hicolor/scalable/apps/menuxray.svg
gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor   # if available
```

Then use `Icon=menuxray` in a `.desktop` file.

> [!NOTE]
> If you ever need a PNG (for a website or a store listing), export it from the SVG, for example with
> `rsvg-convert -w 256 -h 256 menuxray.svg -o menuxray-256.png` or with Inkscape.

## License

The icon is released under the same terms as the MenuXRay project (see the `LICENSE` file in the repository root).
