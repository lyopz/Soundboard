# Soundboard

![App icon](assets/soundboard-icon.png)

**A local DJ-style soundboard for Windows.** Play clips through your microphone while talking, hear the pads in headphones, and build your own library. No accounts or subscriptions. Works as a virtual microphone in Windows apps and games that accept virtual audio inputs. Independent and unofficial; not associated with Discord, Microsoft, or any other vendor.

## Download & install

1. Open [Releases](https://github.com/lyopz/Soundboard/releases/latest) and download **Soundboard-Windows-x64-v1.0.4.zip** (not the source code ZIP).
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

- Click a square DJ pad or its printed shortcut to play. Only the active pad lights; every retrigger flashes its own color (for example, slips/impacts yellow and fart effects pink). Preview plays privately. Live mode sends mic and pads to the selected app through the virtual cable; your local monitor hears pads only.
- **+ ADD AUDIO** imports your own WAV, MP3, FLAC, OGG, M4A, AAC, and Opus clips. Specify start and end times in seconds, up to 180 seconds (3 minutes). FFmpeg is required for most compressed formats.
- Right click a pad to rename or remove it. Removed audio stays on your own disk; it is not restored by an update.
- Adjust independent mic, pad, and master volume. Keep pad volume reasonable.
- Voice FX: Clean, Radio, Robot, Echo, Cavern, Crunch, Masked Hero, Demon, Alien, High Pitch, Deep Voice, and Podium (generic warm resonant baritone, EQ and compression). Podium is not an imitation or clone of any public figure.
- Keyboard shortcuts work while the app is focused; Escape stops clips.
- **UPDATE** checks for newer application releases only. If a newer app is available, open its official GitHub release and download/run the setup package. No automatic executable download or launch occurs. Your personal pads and volume settings remain untouched.

A fresh install includes exactly one original synthesized non-musical starter, Tiny squeak. You can remove it permanently, including across updates, or add your own clips. Existing installations retain all their own sounds and settings; upgrading does not add or remove sounds. Other clips are personal and are not uploaded. Import audio that you are authorized to use. Everyone has their own independent local library.

## Troubleshooting

**Others hear nothing:** start Live Mic, select CABLE Output as the target app microphone, and check the output meter. **You hear nothing:** select your headphones in LISTEN OUT, enable HEAR PADS, and turn up PADS. **Microphone quiet:** raise MIC BOOST gradually. **Cable missing:** run Setup again; restart if requested. **FFmpeg not found:** restart Soundboard after setup or import PCM16 WAV. **Audio cuts out:** use headphones; adjust the target app’s noise suppression or voice isolation only if necessary.

## Privacy & storage

Nothing records or uploads your audio. Personal clips, catalog, and levels live in %LOCALAPPDATA%\Soundboard. Reinstalling does not overwrite these files. UPDATE only checks application versions and offers the verified official release page; it does not download sound files or run remote code. No GitHub credentials are needed. The single bundled starter was created for this app.

## Build from source

Install Python 3.13 x64, run build.ps1 after reviewing it, and install FFmpeg and the official [VB-CABLE](https://vb-audio.com/Cable/) driver for Live Mic. See third-party notices included with the release.
