# Optional services on the Pi

Start with the offline demo in the main README. Keep all secrets outside the repository. Use a user-only file (mode 0600) with the OpenAI API key. The server can use the configured key file without putting it into the TV bundle. Voice dialogue and Gmail synthesis use the OpenAI audio API with the same TV voice (alloy); it is not the iPhone ChatGPT voice.

## TV dialogue

```sh
python3 build/pi/dialog/answer-tv.py --key-file "$HOME/.config/jarvis-voice/openai.env"
```

This separate experimental bridge uses a time-limited conversation and in-memory context. The Samsung app submits recognized text, not raw remote-mic audio. The project does not create ChatGPT conversations from API calls or keep transcripts on disk.

## Gmail

- Use a trusted HTTPS certificate for a hostname that resolves to the Pi from the TV. Keep port 8444 on the LAN.
- Create a Google OAuth web client with redirect URI `https://YOUR-HOST:8444/google/callback`. Put its downloaded JSON in `~/.config/jarvis-gmail/client.json` with mode 0600. The Google account must match the one given to the renderer. The OAuth setup and Gmail service use the same port; run them one at a time.
- Generate a new pairing secret (never reuse the example or copy another deployment). Pass its file to `tools/render.py --mail-pair-file`, together with `--tls-host` and `--gmail-account`. Use a fresh build directory. Repackage the TV app with this build, and give the same file to the Pi service.
  ```sh
  umask 077
  mkdir -p "$HOME/.config/jarvis-gmail"
  python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$HOME/.config/jarvis-gmail/tv-pair"
  ```
- Authorize only when ready to approve the Gmail metadata scope. The helper writes the private authorization URL to the designated file; open it in your own browser. After setup, stop the setup process if still running.
  ```sh
  python3 build/pi/gmail/gmail_metadata.py --setup --cert "$CERT" --tls-key "$TLS_KEY" \
      --link-file "$HOME/.config/jarvis-gmail/setup-url"
  python3 build/pi/gmail/gmail_tv.py --cert "$CERT" --tls-key "$TLS_KEY" \
      --pair-file "$HOME/.config/jarvis-gmail/tv-pair" \
      --openai-key-file "$HOME/.config/jarvis-voice/openai.env"
  ```

Only the allowed TV IP with the pairing secret can request an unread-mail announcement. The Pi reads up to two unread Inbox senders and subjects, no bodies or attachments. These fields are sent to OpenAI for paid synthesis; enable this path only if that is acceptable. No mail sending or scheduled reads. Stop the service when done; 0.5.6 was tested in a temporary 45-minute run.

## Experiments

- `experiments/phone/`: standalone one-shot HTTPS phone/WebRTC test, not required for TV playback. It and Gmail both use port 8444; run separately. Use the same trusted certificate, a server-side API key and explicit `--arm-once`. Do not commit generated pairing files.
- `experiments/codex-remote/`: one text-only round trip with an existing dedicated native thread and authenticated Codex Remote. It needs Python's `websocket-client`, a running local Codex App Server, and a private file containing the test thread ID. No new pairing or TV/Gmail integration is performed by the script.
