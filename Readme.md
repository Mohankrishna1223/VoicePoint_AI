# Hey Meo

Meo listens locally on the Windows default microphone and controls regular Google Chrome windows. It uses Windows speech recognition, accessibility controls, keyboard input and mouse events. It does not need an API key, extension, camera, server or open dashboard.

## Start and stop

Double-click **Meo.exe**. One instance runs at a time. Look for the Meo icon in the notification area, possibly under hidden icons. The agent stays active until you say **Hey Meo, stop listening**, choose **Exit Meo** from the icon's right-click menu or sign out. It does not add itself to Windows startup.

Say **Hey Meo** (pronounced “hey mee-oh”) followed by one command. You can also pause after the wake phrase, wait for the Windows chime and start a command within eight seconds. Each command returns Meo to standby. Say **cancel** during the listening window to dismiss it.

Keep Chrome focused for keyboard and mouse commands. Chrome must be running at the same privilege level as Meo. If Windows blocks a focus change, bring Chrome to the front. Speech recognition is imperfect. Commands execute immediately and can change real tabs or submit forms. Avoid sensitive dictation and check the active tab before pressing Enter. Audio is processed by the installed Windows desktop recognizer. Meo does not save recordings or transcripts.

## Examples

Start each row with **Hey Meo**.

| Goal | Say |
| --- | --- |
| Launch | Open Chrome |
| Open a site in a new tab | Open YouTube, Open GitHub, Open example dot com, Visit example dot co dot in |
| Search | Search for train schedules |
| Manage tabs | New tab, Next tab, Previous tab, Switch to tab three, Switch to GitHub, Close tab two, Close YouTube tab, Reopen closed tab |
| Navigate | Go back, Go forward, Refresh, Zoom in, Reset zoom, Full screen |
| Click | Click Search, Click on Apply, Click, Right click, Double click |
| Move | Center mouse, Move left, Move down 50 pixels, Drag right |
| Scroll | Scroll down, Scroll up, Scroll to top, Page down |
| Type | Type hello world, Press Enter, Press Tab, Press Shift Tab, Press Backspace, Press Escape |
| Edit | Select all, Select word, Copy, Cut, Paste, Undo, Redo, Delete word |
| Find | Find invoice, Press Control F, Focus address bar |

Tab numbers start at one in the current window. Matching by title searches accessible Chrome windows and requires a unique match. **Open YouTube** visits the site. **Switch to YouTube** selects an existing tab. Unknown bare site names are joined without spaces and use .com. Say the full domain for another ending. Named shortcuts are in Commands.cs. Always verify the domain before signing in.

**Click Search** requires a unique visible accessible control with that exact name. Custom canvas controls may need mouse movement and a plain click instead. Movement defaults to 100 pixels. The supported command grammar and keyboard shortcuts are defined in Commands.cs. The agent does not interpret unrestricted instructions or run shell commands.

## Build and verify

Use 64-bit Windows with .NET Framework 4.8, English (United States) desktop speech recognition, an enabled microphone and Google Chrome. Exit Meo before rebuilding.

```powershell
.\build.ps1
.\MeoTests.exe
.\MeoTests.exe chrome
.\Meo.exe
```

The first test uses synthetic speech. The Chrome test temporarily takes focus and operates on a separate profile and local fixture. Leave the keyboard and mouse idle during this test. Actual microphone performance depends on the speaker and environment.

Running `python main.py` also builds Meo if needed and launches it. The original gesture dashboard is optional and separate. To use it, install requirements.txt in a Python virtual environment and run `python dashboard.py`. It controls a temporary browser session at http://127.0.0.1:8010 and is not required for Meo.
