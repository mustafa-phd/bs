---
name: hex
description: Read local Hex dictation history, meeting transcripts, vocabulary, and Hex Annotate screen captures via CLI or read-only MCP. Use when asked about Hex transcripts, dictation vocabulary, or .hexannotation bug captures.
---


# Hex

Local voice appliance for macOS, Windows, and Linux: dictation, no-bot meeting transcription, screen capture (`Hex Annotate`), and a read-only MCP server. Everything runs locally; Hex has no cloud API.

## Key Commands
- Check status: `hex --version`, `hex status --json`
- Meetings: `hex meetings list --since 7d --json`, `hex meetings show latest --md`, `hex meetings chapters latest --json`, `hex meetings search 'query'`, `hex meetings show latest --srt > call.srt`
- Dictation history: `hex history --since 7d --json`, `hex history stats --since 7d --json`
- Vocabulary: `hex vocabulary list --json`, `hex vocabulary add <Term> --sounds-like "wrong1,wrong2"`
- Screen captures: `hex annotate list`, `hex annotate inspect --marks`, `hex annotate zoom --mark 2`, `hex annotate frames --from 0:04 --to 0:06`
- Transcribe file: `hex transcribe meeting.m4a`
- MCP server: `hex mcp` (read-only: `list_meetings`, `search_transcripts`, `get_transcript`, `get_meeting_notes`, `get_chapters`)

## Rules
- Never upload or copy Hex audio, transcripts, or history to another service without explicit request.
- Never delete meetings, clear history, or change retention autonomously.
- Note when a transcript is machine recognition and quote meeting ID and time range with excerpts.
