# Photo Scan

A desktop application for SANE scanners on Linux. It finds your scanner,
scans documents and photographs, and automatically detects and crops the
photographs lying on the scanner bed.

[![Download Photo Scan](docs/download-button.svg)](https://github.com/AHerling/photo-scan/releases/latest)

For Fedora 44 and systems based on it, such as Nobara 44. Free, no account needed.

![Photo Scan in simple mode](data/screenshots/simple-mode.png)

## How to install

**[⬇ Download the latest RPM (version 0.2.1)](https://github.com/AHerling/photo-scan/releases/download/v0.2.1/photo-scan-0.2.1-1.fc44.noarch.rpm)**

1. Click the link above to download the file.
2. Open your downloads folder and double-click the file. Your software app
   opens; click **Install** and type your password when asked.
3. Open **Photo Scan** from your applications menu, with your scanner
   connected and switched on.

To update, do the same with the newest file. All versions are on the
[releases page](https://github.com/AHerling/photo-scan/releases).

<details>
<summary><b>Double-clicking did not work?</b></summary>

Right-click an empty spot in your downloads folder, choose **Open in
Terminal**, type this line and press Enter:

```bash
sudo dnf install ./photo-scan-*.noarch.rpm
```

Type your password when asked; nothing appears while you type, which is
normal. Then confirm the installation. If you have downloaded more than one version, delete
the older files first.

</details>

<details>
<summary><b>How do I remove it?</b></summary>

Remove it in your software app, or run `sudo dnf remove photo-scan` in a
terminal. Your scans are kept.

</details>

**Scanner not found?** See [Permissions](#permissions). **Something else
wrong?** [Tell us about it](https://github.com/AHerling/photo-scan/issues).

Other Linux systems have no ready-made package of the current version; see
[Running from source](#running-from-source).

## The two modes

The **Mode** drop-down in the header switches between them; the app opens in
**Simple mode**.

### Simple mode

The everyday view:

```
Scanner      [ Canon PIXMA MP610 Scanner        ▾]
Colour       [ Full colour                     ▾]
Resolution   [ 1200 dpi                        ▾]
Save to      [ /home/you                       ]  (click to change)
            [ Cancel ] [ Start scan ]
```

The colour list runs from full colour down to black and white, the
resolutions from the highest to the lowest, and only what your scanner
actually offers is shown. The highest resolution up to 1200 dpi is picked to
begin with; a full page at 4800 dpi would be a file of more than 6 GB. While the app is still looking for scanners, or
still reading their options, the controls stay greyed out and the line under
the button says what is happening (*Looking for scanners…*, *Reading the
scanner's options…*, *Ready to scan.*, *Scanning…*).

When the scan finishes, the app looks for photographs in it, cuts them out
and shows them below the form.

### Pro mode

![Photo Scan in pro mode](data/screenshots/pro-mode.png)

The full view: a sidebar with the Scanner, Options and Scan pages,
every SANE option the device exposes, presets, the scanner log and the lock
file. Pick *Pro Mode* in the Mode drop-down.

Both modes drive the same state machine and the same backend. Changing a
value in the simple mode updates the full form too, so switching modes never
loses a setting.

## Running from source

Photo Scan needs Python 3.12 or newer and the system packages listed below.
The dependencies are system packages on purpose: there is nothing to install
into a virtual environment.

On Fedora:

```bash
sudo dnf install python3-pyside6 python3-opencv python3-numpy \
                 qt6-qtimageformats sane-backends sane-airscan avahi
```

Then, from a checkout:

```bash
python3 -m scan_gui
```

or install it into the current environment:

```bash
pip install .
photo-scan
```

### What each package is for

| Package | What it provides |
|---|---|
| `sane-backends` | `scanimage` and the USB scanner drivers |
| `sane-airscan` | eSCL/AirScan support for network and Wi-Fi scanners |
| `avahi` | mDNS discovery, so network scanners can be found |
| `python3-pyside6` | the Qt 6 bindings |
| `qt6-qtimageformats` | reading the TIFF of the scan preview |
| `python3-opencv` | the photo detection and cropping |
| `python3-numpy` | the array handling OpenCV works on |

## Permissions

### USB scanners

On Fedora and other systemd distributions, `sane-backends` gives the logged-in
user access to the scanners it knows; there is nothing to set up. If
`scanimage -L` lists the scanner for root but not for you, unplug it and plug
it in again. Some distributions use a group instead, usually `scanner` or
`lp`; their documentation says which.

### Network scanners

Network scanners advertise themselves over mDNS. AirScan is the recommended
backend for them; after installing `sane-airscan`, `scanimage -L` discovers
them on its own.

If discovery is slow or a scanner is missing:

* check that the Avahi daemon is running: `systemctl enable --now avahi-daemon`;
* make sure the scanner and the computer are on the same network;
* check the firewall.

USB scanners and the older `net` and `saned` backends work as they always
did.

## Using it

The **Scanner** page lists the devices reported by `scanimage -L`; pick one
and the **Options** page is filled with the scanner's own options, read from
`scanimage -A`. Options can be changed and stored as named presets. A scan uses what the form
shows; options left at `--` are not passed on, except that colour and the
highest resolution up to 1200 dpi are used when those are unset.

`scanimage -L` takes a few seconds to probe the backends, so the device list
appears after a short delay.

The **Scan** page starts a scan with the options from the **Options** page:
the raw TIFF goes to the output folder as `000001.tiff`, `000002.tiff`, …, the
progress bar is fed by `scanimage --progress`, and Cancel stops the scanner.
A lock file keeps two scans from colliding.

A scan started in Simple mode is then searched for photographs. They are
written to the output folder as `000001.jpg`, `000002.jpg`, … and previewed in
a thumbnail grid. Up to four are cut out, and photographs touching the edge of
the page are left out; the app says so when that happens, and the full TIFF is
always kept. Scans started in Pro mode are saved as they are.

Settings are stored as JSON in `~/.config/scan-gui/config.json`: the last
device, the output folder and the saved presets.

Photo Scan is a desktop application and has no command line interface.

## Development

```bash
python3 -m unittest discover -s tests -v
```

The window is tested against a fake `scanimage`. The parsers run against captured `scanimage` output fixtures, so no scanner is
needed. The `tests/fixtures` folder holds one real capture
(`scanimage_A_virtual.txt`, from sane-backends' virtual scanner) and one
hand-written fixture (`scanimage_A_pixma.txt`) that mimics the layout of a
Canon PIXMA. The photo tests build synthetic pages (a white sheet with dark
rectangles) and run them through the real OpenCV pipeline, so detection and
cropping are covered without hardware as well.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the code is put
together, and [CHANGELOG.md](CHANGELOG.md) for what changed.

## Packaging

| Format | Where |
|---|---|
| Flatpak | [`packaging/FLATPAK_MANIFEST_GUIDE.md`](packaging/FLATPAK_MANIFEST_GUIDE.md) — the manifest is written by hand, see [`FLATHUB_PACKAGING.md`](FLATHUB_PACKAGING.md) |
| RPM | [`photo-scan.spec`](photo-scan.spec) |

Desktop integration files live in `data/`: the desktop entry, the AppStream
metainfo, the icon and the store screenshots. They are all named after the
application ID, `io.github.AHerling.photo-scan`.

## License

MIT — see [LICENSE](LICENSE).

The AppStream metadata is licensed under CC0-1.0, as AppStream requires.

## A note on AI assistance

Parts of this repository, including the packaging metadata and the
documentation, were written with the help of an AI assistant. The changes
were reviewed and are the responsibility of the maintainer. Commits made
with that help carry an `Assisted-by:` trailer.
