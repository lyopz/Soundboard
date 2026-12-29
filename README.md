# Discord Soundboard

![App icon](assets/soundboard-icon.png)

**A local DJ-style soundboard for Windows.** Play clips through your microphone while talking, hear the pads in headphones, and build your own library. No accounts or subscriptions. Independent unofficial companion app; not associated with Discord.

## Download & install

1. Open [Releases](https://github.com/lyopz/Soundboard/releases/latest) and download **Soundboard-Windows-x64-v1.0.2.zip** (not the source code ZIP).
2. Extract the **whole ZIP** into a folder and double-click **Setup.exe** (or Install.cmd).
3. Setup copies the app to your profile, creates shortcuts, installs FFmpeg via Windows Package Manager if missing, and downloads the official signed VB-CABLE driver if needed. Approve the vendor administrator prompt and click Install Driver. Restart if requested. Setup never changes your default devices or reboots automatically.
4. Open **Discord Soundboard** from your Desktop or Start menu. The Windows app is independently produced and not code-signed; verify the release's SHA-256 before installing. The VB-Audio driver is separately signature-checked.

## First time in Discord

| Soundboard | Discord Voice & Video |
| --- | --- |
| **MIC INPUT**: your physical microphone | Input Device: **CABLE Output (VB-Audio Virtual Cable)** |
| **LISTEN OUT**: your headset or speakers | Output Device: your normal headset or speakers |
| **START LIVE MIC** | Input Profile: **Studio** if available (filters may erase sound effects) |
| **HEAR PADS** enabled | Test the mic before entering a group |

Headphones prevent sound effects from feeding back into the physical mic. Restore Discord's physical microphone input when you stop the deck.

## Controls

- Click a square DJ pad or its printed shortcut to play. Only the active pad lights; every retrigger flashes its own color (for example, slips/impacts yellow and fart effects pink). Preview plays privately. Live mode sends mic and pads to Discord; your local monitor hears pads only.
- **+ ADD AUDIO** imports your own WAV, MP3, FLAC, OGG, M4A, AAC, and Opus clips. Specify start and end times in seconds, up to 180 seconds (3 minutes). FFmpeg is required for most compressed formats.
- Right click a pad to rename or remove it. Removed audio stays on your own disk; it is not restored by an update.
- Adjust independent mic, pad, and master volume. Keep pad volume reasonable.
- Voice FX: Clean, Radio, Robot, Echo, Cavern, Crunch, Masked Hero, Demon, Alien, High Pitch, Deep Voice, and Podium (generic warm resonant baritone, EQ and compression). Podium is not an imitation or clone of any public figure.
- Keyboard shortcuts work while the app is focused; Escape stops clips.
- **UPDATE** checks for approved starter sounds and newer app releases. If a newer app is available, open its official GitHub release and download/run the setup package. No automatic executable download or launch occurs. Your personal pads and volume settings remain untouched.

26 original synthesized non-musical starter effects ship with Soundboard. Other clips are personal and are not uploaded. Import audio that you are authorized to use. Everyone has their own independent local library.

## Troubleshooting

**Friends hear nothing:** start Live Mic, select CABLE Output in Discord, and check the output meter. **You hear nothing:** select your headphones in LISTEN OUT, enable HEAR PADS, and turn up PADS. **Microphone quiet:** raise MIC BOOST gradually. **Cable missing:** run Setup again; restart if requested. **FFmpeg not found:** restart Soundboard after setup or import PCM16 WAV. **Audio cuts out:** try Studio in Discord and headphones.

## Privacy & storage

Nothing records or uploads your audio. Personal clips, catalog, and levels live in %LOCALAPPDATA%\Soundboard. Reinstalling does not overwrite these files. UPDATE validates data size, type, and SHA-256 hashes from the repo manifest; never executes remote code. No GitHub credentials are needed. The starter sounds in shared were created for this app.

## Build from source

Install Python 3.13 x64, run build.ps1 after reviewing it, and install FFmpeg and the official [VB-CABLE](https://vb-audio.com/Cable/) driver for Live Mic. See third-party notices included with the release.
