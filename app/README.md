# Live page

A web page, running on your computer, that shows what the compass measures and changes its settings. It connects to the board over USB or Bluetooth.

With it you can:

- see the direction the wearer faces and the raw sensor readings, live
- change the vibrations for north and south, and when they come
- tell the board how the box is worn
- save the settings to a file and load them back
- record the readings as CSV files, in `recordings/`
- send a new program to the board, also over Bluetooth (this needs the project's [bootloader](../bootloader/README.md))

## Run

You need Python 3 and pyserial (`pip install pyserial`). The page was made and tested on Linux.

```sh
python3 app/live_view.py
```

Open <http://localhost:8765> and choose the device. To connect directly at the start, add the USB port or the address of the Bluetooth module to the command.

For Bluetooth, first pair the module (HC-05 or HC-06) in the computer's settings. The PIN is usually 1234. The module accepts one connection at a time.

## Files

- `live_view.py`: the server and the page
- `board_update.py`: sends a program to the bootloader
- `recommended_settings.json`: the settings offered as recommended. To change them, replace this file with one exported from the page.
