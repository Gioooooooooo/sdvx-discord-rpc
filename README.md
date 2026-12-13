# SDVX Discord RPC

Discord Rich Presence for the official PC version of **SOUND VOLTEX EXCEED GEAR** (Konasute), plus a YuanCon controller knob bridge and a few settings tools.

Nothing here injects into the game, patches game files or changes controller firmware.

## Features

- **Rich Presence** (`sdvx_rpc.py`): shows elapsed play time from the `sv6c.exe` process start, and clears the status when the game closes.
- **Song and chart details** (`sdvx_presence_data.py`): reads the current song, difficulty, level and score from the local [sdvx_helper](https://github.com/dj-kata/sdvx_helper) WebSocket (`ws://127.0.0.1:8767`). It shows your personal best while you're choosing a song and keeps a session play count. As a fallback, put the title on line 1 and the difficulty on line 2 of a UTF-8 `chart.txt`.
- **YuanCon knob bridge** (`yuancon_knob_bridge.py`): reads only the YuanCon mouse-mode collection (VID `1CCF`, PID `101C`) through Raw Input and turns knob motion into the game's existing keyboard laser binds. It does this only while `sv6c.exe` is focused. Ctrl+Alt+F8 toggles it and Ctrl+Alt+F9 quits.
- **Quick restart** (`SDVX_Quick_Restart.ps1`): watches for the game to close and reopens the local launcher once.
- **Settings tools**: read-only UI Automation inspectors for the Konasute settings app (`inspect_settings.py`, `snapshot_settings.py`, `selected_settings.py`, `verify_sdvx_bindings_ui.py`), plus `save_sdvx_screenshot_binds.py`, which backs up the settings XML and then writes a set of key binds into it.
- **Diagnostics**: `diagnose_yuancon.py` / `Test_YuanCon_Knobs.cmd` run a 15-second read-only knob-mode test. `Restore_Windows_USB_Sounds.ps1` puts back the Windows USB connect/disconnect sounds.

## Setup

1. Install Python 3.13 on Windows and create the environment:

   ```powershell
   py -3.13 -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```

2. For song details, download [sdvx_helper](https://github.com/dj-kata/sdvx_helper) (Apache-2.0) into `sdvx_helper\sdvx_helper\`, then set it to capture the SDVX window directly. It isn't included in this repository.
3. Set your Discord application ID and options in `config.json`.
4. Start Discord desktop, run `Start_SDVX_RPC.cmd`, then start the game.

End-user notes are in `README.txt`, and the knob workaround is described in `YUANCON_SOFTWARE_FIX.txt`.

## Tests

```powershell
.venv\Scripts\python.exe -m unittest -v test_sdvx_presence_data
```

## Not included

Third-party software isn't included: the sdvx_helper builds and source, and the YuanCon firmware updaters. Logs, lock files, backups and machine-specific settings snapshots are left out too.
