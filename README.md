# Soundboard

![App icon](assets/soundboard-icon.png)

**A local DJ-style soundboard for Windows.** Play clips through your microphone while talking, hear the pads in headphones, and build your own library. No accounts or subscriptions. Works as a virtual microphone in Windows apps and games that accept virtual audio inputs. Independent and unofficial; not associated with Discord, Microsoft, or any other vendor.

## Download & install

1. Open [Releases](https://github.com/lyopz/Soundboard/releases/latest) and download **Soundboard-Windows-x64-v1.0.11.zip** (not the source code ZIP).
2. Extract the **whole ZIP** into a folder and double-click **Setup.exe** (or Install.cmd).
3. Setup copies the app to your profile, creates shortcuts, installs FFmpeg via Windows Package Manager if missing, and downloads the official signed VB-CABLE driver if needed. Approve the vendor administrator prompt and click Install Driver. Restart if requested. Setup never changes your default devices or reboots automatically.
4. Open **Soundboard** from your Desktop or Start menu. The Windows app is independently produced and not code-signed; verify the release's SHA-256 before installing. The VB-Audio driver is separately signature-checked.

## Use with voice chat, calls or games

Soundboard is a Windows virtual microphone mixer. It can be used with Discord, Zoom, Teams, WhatsApp desktop, and games **where the app accepts a selectable virtual microphone**.

| In Soundboard | In the app or game's audio settings |
| --- | --- |
| **MIC INPUT**: your physical microphone | Microphone/Input Device: **CABLE Output (VB-Audio Virtual Cable)** |
| **LISTEN OUT**: your normal headset or speakers | Speaker/Output Device: your normal headset or speakers |
| **START LIVE MIC** | Choose the virtual microphone, then test before joining a group |
| **HEAR PADS** enabled | Keep your own output device unchanged |

The deck mixes your real voice and sound pads into **CABLE Input** internally. VB-CABLE sends that mix to **CABLE Output**, which appears as the microphone to the target app. Do not set Windows default speaker output to CABLE Input: that would also send game or desktop audio into the virtual microphone.

If the target app follows the Windows default microphone rather than offering a device picker:

1. Open Windows **Settings → System → Sound → Input** ([Microsoft guidance](https://support.microsoft.com/en-gb/windows/hardware/drivers/how-to-set-up-and-test-microphones-in-windows)).
2. Select **CABLE Output (VB-Audio Virtual Cable)** as the input device. Leave the Windows output device set to your real headset or speakers.
3. Rejoin the call or restart the app/game if it does not immediately detect the device.
4. When you're done, restore your physical microphone as the app or Windows default input.

### App-specific tips

- **Discord:** Voice & Video → Input Device → CABLE Output. Select your headset for output. If available, choose Studio input profile or turn off voice isolation/noise suppression if it removes sound effects. [Discord input help](https://support.discord.com/hc/en-us/articles/214925018-Where-d-my-Audio-Input-go-Various-Voice-Issues).
- **Zoom and Microsoft Teams:** open their audio/device settings, choose CABLE Output as microphone and your usual headset as speaker. Test the mic first. If noise suppression eats the sound effects, adjust it if the app allows. [Zoom audio troubleshooting](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060612) · [Teams device settings](https://support.microsoft.com/en-us/teams/notifications-settings/manage-your-device-settings-in-microsoft-teams).
- **WhatsApp desktop / other calling software:** compatibility is unverified. Choose CABLE Output in call audio settings if the app permits it, or use its supported input settings. See [WhatsApp Windows calls](https://faq.whatsapp.com/1153602608602452?cms_platform=windows-desktop&helpref=faq_content). WhatsApp [web troubleshooting](https://faq.whatsapp.com/846009687015768/?cms_platform=web&helpref=faq_content) advises against virtual audio devices. If blocked, restore the physical microphone; do not bypass app restrictions.
- **Games, Xbox app/Game Bar and similar clients:** use the game's voice-chat or Windows input setting if supported. Some games, anti-cheat/voice clients, remote app environments and console hardware reject virtual microphones or have restricted device choices. Compatibility is not guaranteed. [Steam voice settings](https://help.steampowered.com/en/faqs/view/1E45-57ED-9153-7EF4).
- If an app cannot see the mic, enable the appropriate app/desktop microphone permission in Windows Settings → Privacy & security → Microphone, confirm the cable is installed, and restart the app if necessary. [Windows mic permissions](https://support.microsoft.com/en-us/windows/privacy/turn-on-app-permissions-for-your-microphone-in-windows).

**Use headphones** to prevent feedback. Soundboard's local monitor plays only the pads, never your mic. Loudness and effects depend on target apps' speech-processing settings. Do not grant unneeded microphone permissions.

## Controls

- Click a square RGB hardware-style pad or its printed shortcut to play. The matrix adapts to the window without scrolling; use PREV/NEXT to navigate banks of up to 64 pads. Assigned keys still work regardless of which bank is visible. Hover a compact pad for its full name and shortcut. Only the active pad lights; every retrigger flashes its own color (for example, slips/impacts yellow and fart effects pink). Preview plays privately. Live mode sends mic and pads to the selected app through the virtual cable; your local monitor hears pads only.
- **+ ADD AUDIO** imports your own WAV, MP3, FLAC, OGG, M4A, AAC, and Opus clips. Specify start and end times in seconds, up to 180 seconds (3 minutes). FFmpeg is required for most compressed formats.
- Right click a pad to rename or remove it. Removed audio stays on your own disk; it is not restored by an update.
- Adjust independent mic, pad, and master volume. PADS supports up to 200% amplification (2× level before the safety limiter); start low and increase gradually to protect listeners. Output and local monitor remain peak-limited.
- Voice FX: Clean, Masked Hero, Demon, High Pitch, Deep Voice, Podium (warm resonant baritone), UWU (bright and cute), E-girl (subtle higher tone), and Goth Mommy Milkers (low, warm, husky tone). The three character presets use distinct local pitch, formant-like EQ and gentle dynamics; these are generic effects, not voice clones or guarantees of any particular vocal identity.
- Right-click any pad → Set keybind, then press a letter, number, F1–F12, or a Ctrl/Alt/Shift combination. Assign it or Clear to unbind. Conflicts are blocked until the other pad is cleared. The label stays with the same pad when renamed, reordered or updated. Old automatic shortcuts are initially preserved. Shortcuts normally work only while Soundboard is focused, not while typing in an editor/dialog. Escape stops clips while Soundboard is focused.
- **PAD LOCK (optional):** when playing with a controller, explicitly enable PAD LOCK to register your assigned keyboard shortcuts through ordinary [Windows global hotkeys](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey). Windows routes only successfully registered assigned keys to Soundboard globally; other keyboard keys and the controller are untouched. Games using raw input may still see the registered key or may not deliver the global hotkey. **Ctrl+Alt+F11** always releases the registrations when the lock is active. If that emergency combination cannot register, PAD LOCK stays off. Windows-reserved F12, Alt+F4, and conflicting keys are skipped and reported. The lock is off on each launch and automatically releases for editing, modal dialogs, updates and when closing; enable again only when ready. Do not leave it on while typing. Exclusive fullscreen and games may prevent Windows hotkeys from reaching the app; normal borderless/windowed settings may work better. No game integration, hooks, or anti-cheat bypass; compatibility is not guaranteed.
- **UPDATE** checks the official GitHub release. If a newer version has a published SHA-256 and validated ZIP asset, confirm the download, then explicitly choose Apply Update / Restart. No uninstall, reinstall, administrator access or driver changes needed. The app verifies the size and digest, replaces only the executable after it closes, tests startup and rolls back if startup fails. Portable copies or releases without an official digest use the verified release page instead. Your personal pads and settings are untouched.

A fresh install has zero preinstalled sounds. Add your own clips. Upgrading retires only the old bundled starter-pad entries, keeps a backup of the original catalog, and never deletes WAV files, personal imported pads, or personal settings. Other clips are personal and are not uploaded. Import audio that you are authorized to use. Everyone has their own independent local library.

## Troubleshooting

**Click then silence:** check that PADS and MASTER are raised and the PAD meter moves. LOCAL TEST plays a private 1.2-second test tone and switches away from the virtual mic; START LIVE MIC restores live routing. If preview is silent, select the actual headset in LISTEN OUT. AUDIO CHECK shows source duration/peak, rendered frames, pad and monitor peaks, selected devices and stream errors; copy it for troubleshooting. Previously imported silent stereo clips may need re-importing from the original. **Others hear your voice but not the pads:** start Live Mic, mute only the Soundboard MIC, play a pad, and watch the PAD meter. In Windows Settings → System → Sound → Input, select CABLE Output and use its input level/test meter; you should see the signal from the pad. Do not use the Windows speaker output set to CABLE Input. If Windows shows signal but Discord does not, choose CABLE Output in Discord Voice & Video, select Studio input profile if offered, disable noise suppression/voice isolation when appropriate, then test voice-activity/sensitivity or push-to-talk normally. Filters and voice gating can suppress short sound effects. Restore mic settings afterward. **You hear nothing:** select your headphones in LISTEN OUT, enable HEAR PADS, and turn up PADS. **Microphone quiet:** raise MIC BOOST gradually. **Cable missing:** run Setup again; restart if requested. **FFmpeg not found:** restart Soundboard after setup or import PCM16 WAV. **Audio cuts out:** use headphones; adjust the target app’s noise suppression or voice isolation only if necessary.

## Privacy & storage

Nothing records or uploads your audio. Personal clips, catalog, and levels live in %LOCALAPPDATA%\Soundboard. Reinstalling does not overwrite these files. UPDATE downloads only verified application release archives after you approve. It does not download sound files, and never runs the release installer. No GitHub credentials are needed. No sound files are bundled.

## Build from source

Install Python 3.13 x64, run build.ps1 after reviewing it, and install FFmpeg and the official [VB-CABLE](https://vb-audio.com/Cable/) driver for Live Mic. See third-party notices included with the release.

## Beat Lab

Switch to the separate **BEAT LAB** tab to create your own local beats with imported samples. The board starts empty and no music or sound files are included. Import a sample (up to 15 seconds); use + TRACK to reuse any sample from your own local library. Up to eight tracks, each with sixteen toggleable sixteenth-note steps, per-track levels and a 40–240 BPM tempo. A track name plays its sample manually; right-click to rename the sample or remove the track without deleting the file. Set LAB VOL and press PLAY/STOP to loop your board. Switching tabs keeps the beat, pad library and audio route running.

Use **SAVE BOARD** to name a complete board (sample assignments, steps, BPM and levels), choose a saved board in the local picker and LOAD it later. Working draft changes are stored locally, not uploaded. Saved named boards and imported samples remain separate from the Soundboard pad library in %LOCALAPPDATA%/Soundboard/beat_lab. Updating the application does not replace these directories.

Beat Lab playback is local-only by default. Start Live Mic in Soundboard first if you intentionally want to share a beat. Then enable **SEND TO CABLE** in Beat Lab and confirm; it mixes the beat once into the same virtual microphone alongside your voice and pads. Turning the toggle off returns to local-only monitoring without restarting playback. If you are live with no listening output, choose your actual headset first. The cable toggle starts off on every launch and resets when you restart audio routing; boards never autoplay. The global output limiter still applies to the mixed audio. Use your own authorized audio only.

### Performance Grid and nested Sample Lab

Beat Lab now opens with a 64-square performance grid. Click an empty square to select it, then IMPORT TO PAD or ASSIGN a previously imported local sample. Click an assigned square to play its one-shot. Right-click for rename, clear or EDIT / BUILD. The four tactile dials are non-destructive: gain, sampler pitch (changes length), low-pass tone, and decay/shortening. Changes take effect the next time the square plays. Several squares can sound together (16-voice ceiling); retriggering the same square restarts its one-shot.

EDIT / BUILD opens that square's nested Sample Lab: the eight-track sequencer, with existing sample library, step toggles, BPM, gains, and manual audition. Work on a layered pattern, then **SEAL / SAVE TO PAD** bounces one 16-step measure to a new local WAV and assigns it to the square. Reopening that square lets you edit the original tracks/steps rather than destructively editing its bounce. The previous bounce remains available to older saved grids; draft edits do not alter the playable bounce until sealed again. The Standalone button returns to your existing sequencer and named boards/draft. Switching display tabs does not stop playback; opening a different actively playing sequencer project asks before stopping it.

SAVE PAD BOARD and LOAD save and restore the complete 64-square grid, including each nested project, rendered references, labels, knob settings and grid volume. These are separate from named Sample Lab sequencer boards. Imported sample files and all rendered bounces are local in %LOCALAPPDATA%/Soundboard/beat_lab; updates preserve this folder.

**LOAD ORIGINAL KIT** is optional: after you approve, Soundboard locally synthesizes eight original nonmusical drum hits (kick, snare, clap, closed/open hats, tom, rim, shaker) and assigns only empty squares. Existing pads are not overwritten, no samples are bundled, and nothing is played or uploaded. Performance pads and the Sample Lab share the same frame-clocked audio mix: local only by default, with SEND TO CABLE as an explicit confirmed opt-in. See [the hardware workflow design note](BEAT_LAB_DESIGN.md) for references and future opportunities.
