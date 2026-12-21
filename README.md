# Shaurya Fall

Talk to your Windows PC. Claude moves the arrow.

It uses the Claude Code app you are already signed in to, so there is no API key. It does use your Claude plan's normal limits.

## Start

1. Install [Claude Code](https://claude.com/claude-code) and sign in. Install uv: `winget install astral-sh.uv`
2. Double-click `Shaurya Fall.cmd`. The first start downloads the speech model (about 500 MB).

To make a real app with a Desktop shortcut: `uv sync`, then `uv run python build.py`. It goes in your user folder, under `ShauryaFall`.

| Do this | What happens |
|---|---|
| Click the **mic** on the pill | It keeps listening until you click it again. Just talk |
| Hold **Ctrl+Space**, talk, let go | It starts working |
| Tap Ctrl+Space, or click the pill | Open the chat and type |
| Press **Esc twice** | Everything stops |
| Right-click the pill | Show-only mode, privacy, voice, model, quit |

Give it several tasks at once, or more while it works: it does them one by one. Say "stop" or press Esc twice to drop them all.

Replies are text in the chat window. To hear them too, right-click the pill and tick "Speak replies".

If another app owns Ctrl+Space, it uses Ctrl+Shift+Space. The pill tells you which at start.

## Safety and privacy

- While it works, pictures of your main screen, button names and your request go to Claude (Anthropic). "Share only the window in front" blacks out the rest.
- Your voice is turned into text on this PC. The recording is not sent.
- With the mic on, everything it hears is turned into text here and the text goes to Claude, which ignores what is not meant for it. That uses a little of your plan, and it can misjudge. Turn the mic off near videos, calls and other people.
- It asks before clicks and keys that look like sending, deleting, buying, installing or approving, and before anything in a terminal, code editor or the Claude app. This check goes by names and words, so it can miss an unlabelled button. Watch it work.
- It never types in password boxes, and blacks them out of the pictures, when Windows reports them as password boxes.
- Claude gets only the screen tools in `server.py`: no files, no shell. They listen on this PC only, behind a random token.

## Limits

- Main monitor only.
- It cannot control windows running as administrator.
- Claude has its own arrow and presses most things without touching your pointer. A few things have no such way (right-clicks, dragging, games, some drawn-on screens). For those it borrows your mouse for a moment, then puts it back.

## Code

| File | Job |
|---|---|
| `shauryafall/brain.py` | Runs Claude |
| `shauryafall/server.py` | The tools Claude can use |
| `shauryafall/control.py` | Screen, mouse, keyboard |
| `shauryafall/safety.py` | When to ask you first |
| `shauryafall/voice.py` | Speech to text |
| `shauryafall/ui.py` | Pill and arrow |
| `shauryafall/chat.py` | Chat window |

Tests: `python -m pytest`. Real test with Claude on a small window: `python -m tests.live`.

The idea comes from [Freefall](https://github.com/walidboulanouar/freefall). The code here is written from scratch.
