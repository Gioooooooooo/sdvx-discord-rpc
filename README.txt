SOUND VOLTEX EXCEED GEAR -- Discord Rich Presence

1. Start Discord Desktop (not just Discord in the web browser).
2. Double-click Start_SDVX_RPC.cmd. Leave that window open.
3. Start SOUND VOLTEX EXCEED GEAR as usual.
4. The RPC automatically starts the included sdvx_helper when the game opens.
   To show current song/chart name, configure sdvx_helper to capture the SDVX game
   window directly. It serves chart title/difficulty/level on
   ws://127.0.0.1:8767. No OBS required for direct capture.
   Start_SDVX_Helper.cmd can also launch the helper manually.

Discord will show the elapsed playtime starting from sv6c.exe's launch time.
When you exit the game, the activity is cleared; when Discord closes it waits.
No game files or memory are modified. The helper recognizes game images.
The bridge is installed to your Windows Startup folder so it starts silently
after login. Use Start_SDVX_RPC.cmd if you want a visible debug console.
The latest log is SDVX_RPC.log, in this folder.

If the helper cannot recognize charts, you can manually write a UTF-8 file
named chart.txt containing the song title on line 1 and difficulty on line 2.

YuanCon knob issue: Mouse movement indicates mode 1 or 2, not EAC mode 3.
Quit SDVX and unplug the YuanCon controller. While plugging it back in,
hold BT-C (on older models START+BT-C) until lights flash.
Run Test_YuanCon_Knobs.cmd to open Windows game-controller properties.
After that, start game. Official EAC/Konasute uses analog knobs natively;
you should NOT try to keybind the knobs as normal keyboard keys.

Source for mode instructions:
https://rhythm-cons.wiki/commercial/yuancon/yuancon/
