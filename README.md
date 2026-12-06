# Jarvis TV

A voice-and-face prototype for Samsung Tizen TV, with a Raspberry Pi on the same LAN. The TV displays an animated avatar and plays the response through its speakers. The Pi generates the audio and mouth-animation timing; the TV follows the audio clock.

**Last TV-tested build:** 0.5.6 on Samsung Q60A (Tizen 6.0), including Russian Gmail playback. This repository contains the source and build instructions, not a signed WGT or the original household configuration. [Инструкция на русском](README.ru.md).

| Remote | Action |
| --- | --- |
| OK | Open Samsung's keyboard. Hold the remote mic button, speak, release, then choose Done to submit. Back cancels. |
| ↑ | Play the demo and animate the mouth. The repository build generates a synthetic test tone. |
| ↓ | Request unread Gmail headers in Russian, when Gmail is configured. |
| → | Connect the LAN expression bridge. |

The dedicated microphone button belongs to Samsung. On the tested TV, Jarvis could not capture raw remote-mic audio or intercept the global voice button. Samsung dictation can distort Russian speech while its keyboard is set to English. Try “Почта”, “Pochta” or “Check my mail”; ↓ bypasses dictation.

## Build and run

1. On the Pi, use Python 3 and FFmpeg. For the offline Gmail fixture, also install eSpeak NG. To sign and install the TV app, use Tizen Studio with the Samsung TV extension, a TV certificate profile, and Developer Mode on the TV.
2. Render for your LAN. Replace the documentation addresses with yours. Omit Gmail setup for the offline demo.
   ```sh
   python3 tools/render.py --pi-ip 192.0.2.10 --tv-ip 192.0.2.20 --lan 192.0.2.0/24
   ```
3. In two shells on the Pi (from the repo), start the offline demo and manifest:
   ```sh
   python3 build/pi/expressions/bridge.py
   python3 build/pi/diagnostics/manifest.py
   ```
4. Import `build/tv` as a Tizen TV web project. Package it with your own Samsung TV certificate, install it on the registered TV, launch Jarvis TV, and press ↑. The generated tree is private and ignored by Git.
5. For optional voice dialogue and Gmail, see [service setup](docs/services.md). For what was actually tested, see the [project log](docs/milestones.md).

The Pi listeners are for a trusted home LAN only. Do not expose them to the Internet. OpenAI voice calls use a server-side API key and incur API usage. The optional Codex Remote experiment and phone demo are independent of the installed TV app.
