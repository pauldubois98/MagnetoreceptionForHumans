# Live page

A web page that shows what the compass measures and changes its settings. There are two ways to use it:

- **On a phone or a computer, with nothing to install:** open <https://pauldubois98.github.io/MagnetoreceptionForHumans/> in Chrome and follow “How to connect”. Tested with Chrome on Android.
- **From this folder, on a computer:** a small Python program talks to the board over USB or Bluetooth, and shows the same page in any browser. The rest of this file is about this one.

The page has five tabs: Compass, Vibration, When to buzz, Setup and Data. With it you can:

- see the direction the wearer faces and the raw sensor readings, live
- change the vibrations for north and south, try them before saving, and choose when they come
- tell the board how the box is worn
- save the settings to a file and load them back
- record the readings as CSV files, in `recordings/` (or in the downloads, without the Python program)
- send a new program to the board, also over Bluetooth (this needs the project's [bootloader](../bootloader/README.md))

## Run

You need [uv](https://docs.astral.sh/uv/), and Python 3.10 or later installed on the system: the Python versions that uv downloads cannot use Bluetooth. The page was made and tested on Linux. From the project folder:

```sh
uv run app/live_view.py
```

Open <http://localhost:8765> and choose the device. To connect directly at the start, add the USB port or the address of the Bluetooth module to the command.

For Bluetooth, first pair the module (HC-05 or HC-06) in the computer's settings. The PIN is usually 1234. The module accepts one connection at a time.

## Files

In `app/`:

- `live_view.py`: the server
- `board_update.py`: sends a program to the bootloader
- `server.js`: connects the page to the server

In [`docs/`](../docs), which GitHub Pages publishes:

- `index.html`: the page, the same in both cases
- `board.js`: does the work of `live_view.py` and `board_update.py` in the browser, with Web Serial. The server sends `server.js` in its place.
- `recommended_settings.json`: the settings offered as recommended. To change them, replace this file with one exported from the page.
- `firmware_nano.hex`: the program that “Update the board” sends, built from [`firmware/`](../firmware)

## Changing the code

Check and format it with ruff before committing:

```sh
uv run ruff check
uv run ruff format
```

`live_view.py` and `docs/board.js` follow the same rules: a change to one usually needs the same change in the other.
