# Project milestones

- **0.2–0.3:** Samsung home-screen tile and animated avatar. The phone played audio and the TV followed mouth timing. Native browser audio worked in a live phone test; eyebrow, eye and blink animation were added.
- **0.4.x:** Samsung remote dictation transferred text to the Pi. Audio and face played together on the TV. Buffering and replay guards addressed early duplication and truncation. A three-turn dialogue with working conversational context was confirmed on the TV.
- **0.5.x:** Enter/Done submits dictation; Back cancels. A longer conversational session was tried. Gmail is opt-in and limited to sender and subject on explicit request. Both dialogue and mail use the same TV voice.
- **0.5.6:** Pressing ↓ bypasses imperfect Russian dictation. The Russian Gmail playback was confirmed on Samsung. The prototype was tested in a temporary session, not as an always-on service.
- **Codex Remote:** a separate native test thread received a verified text reply via the ChatGPT account without an API key. It did not replace Jarvis TV's API backend or connect TV conversations to ChatGPT history.
