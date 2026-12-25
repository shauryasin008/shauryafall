# Shaurya Fall

Talk to your Windows PC. AI moves the arrow.

## Start (free, with NVIDIA)

1. Download `ShauryaFallSetup.exe` from the [latest release](../../releases/latest) and double-click it. Windows may say "unknown publisher", because the app is not signed: choose **More info**, then **Run anyway**, only if you got it from this page.
2. The first start asks which AI to use: Claude or NVIDIA. For NVIDIA it then asks for a free key from [build.nvidia.com](https://build.nvidia.com/settings/api-keys). Paste it. Use your own key, never someone else's.
3. It downloads the speech model by itself (about 500 MB, one time) and is ready.

The model is Nemotron 3.5 Super VL. It is NVIDIA's trial service: it has a speed limit, its terms are for trying things out, and it is slower and makes more mistakes than Claude. When NVIDIA cannot take pictures, the app says so and works from button names only.

**With Claude instead:** install [Claude Code](https://claude.com/claude-code), sign in, and choose "Claude" on the first start. There is no API key; it uses your plan's normal limits.

**From source:** install uv (`winget install astral-sh.uv`), then double-click `Shaurya Fall.cmd`.

| Do this | What happens |
|---|---|
| Click the **mic** on the pill | It keeps listening until you click it again. Just talk |
| Hold **Ctrl+Space**, talk, let go | It starts working |
| Tap Ctrl+Space, or click the pill | Open the chat and type (unless you hid it) |
| Press **Esc twice** | Everything stops |
| Right-click the pill | Hide or show the chat, Claude model and effort, show-only mode, privacy, voice, quit |

**Exact typing:** say "type ..." or "लिखो ..." and the rest of the sentence is typed at the cursor, word by word, without going to the AI. For longer text say "start typing" ("लिखना शुरू करो") and end with "stop typing" ("लिखना बंद करो"). It never presses Enter and does not type into terminals.

Give it several tasks at once, or more while it works: it does them one by one. Say "stop" or press Esc twice to drop them all.

When a task works, it says nothing and is ready for the next one. If you asked a question or something failed, one line shows on the pill. The full text is in the chat window. To hear replies too, right-click the pill and tick "Speak replies".

If another app owns Ctrl+Space, it uses Ctrl+Shift+Space. The pill tells you which at start.

You can also pick **ChatGPT**: it runs through the Codex app signed in with your ChatGPT account and uses your ChatGPT plan's limits. Codex's own shell, browser and plugins are switched off for it.

## Safety and privacy

- While it works, pictures of your main screen, button names and your request go to the AI you chose: NVIDIA, or Claude (Anthropic). "Share only the window in front" blacks out the rest.
- Your voice is turned into text on this PC. The recording is not sent.
- With the mic on, everything it hears is turned into text here and the text goes to the AI, which ignores what is not meant for it. That uses a little of your plan, and it can misjudge. Turn the mic off near videos, calls and other people.
- It asks before clicks and keys that look like sending, deleting, buying, installing or approving, and before anything in a terminal, code editor or the Claude app. This check goes by names and words, so it can miss an unlabelled button. Watch it work.
- Right-click the pill and tick **Ask only for private or risky things** to be asked less. Then it sends, posts, installs, deletes to the Recycle Bin and closes programs without asking. It asks only for private details, payments, deleting for good, running commands, registry changes and giving Claude permissions. With the mic always on, something it mishears could be sent, so check the chat it is in.
- It never types in password boxes, and blacks them out of the pictures, when Windows reports them as password boxes.
- Your NVIDIA key is encrypted by Windows for your user account and is only sent to NVIDIA.
- The AI gets only the screen tools in `server.py`: no files, no shell. They listen on this PC only, behind a random token.

## Limits

- Main monitor only.
- It cannot control windows running as administrator.
- The AI has its own arrow and presses most things without touching your pointer. A few things have no such way (right-clicks, dragging, games, some drawn-on screens). For those it borrows your mouse for a moment, then puts it back.

## Code

| File | Job |
|---|---|
| `shauryafall/brain.py` | Runs Claude |
| `shauryafall/nvidia.py` | Runs NVIDIA's model |
| `shauryafall/setup.py` | First-start window |
| `shauryafall/server.py` | The tools the AI can use |
| `shauryafall/control.py` | Screen, mouse, keyboard |
| `shauryafall/safety.py` | When to ask you first |
| `shauryafall/voice.py` | Speech to text |
| `shauryafall/ui.py` | Pill and arrow |
| `shauryafall/chat.py` | Chat window |
| `shauryafall/models.py` | Claude models and effort levels |

Tests: `python -m pytest`. Real test with Claude on a small window: `python -m tests.live`.

The idea comes from [Freefall](https://github.com/walidboulanouar/freefall). The code here is written from scratch.

## Live listening

With "Always listen" on, apps and sites open as soon as they are named ("Instagram खोल के ..."), and Claude gets each part of
the request at every short pause. If people keep talking, the speech is cut every 8 seconds, so a request is not held back.
Questions are answered in Notepad. The answers are kept in `~/.shauryafall/answers`.

An NVIDIA graphics card makes this much faster and more accurate. Install its speech libraries once (2 GB):
`uv pip install --target ~/.shauryafall/cuda nvidia-cublas-cu12 nvidia-cudnn-cu12`
Without them the app uses the processor and a smaller speech model, and only acts at the pauses.

"Learn my voice" in the menu makes the open microphone follow one person. Talk for 15 seconds somewhere quiet. The voiceprint is
encrypted and stays in `~/.shauryafall/voice.print`; "Forget my voice" deletes it. It is a filter, not a lock: a recording of you, or a
very similar voice, can get through.

## Answering a chat while you are busy

Say "I'm busy, talk to Asha for me". It answers the open chat as your AI assistant: each message starts with "🤖 AI:", and it
never pretends to be you. It touches only that chat window, tells you out loud when something matters, and stops on "stop",
double Esc, or after an hour. Right-click the pill and choose **People** to write each person's name on WhatsApp, Instagram and Snapchat; it opens the right chat without asking. The list is encrypted on your PC. The text
is part of what Claude is told. Anything about your partner is written only in the chat with them, and the log never holds what you say.

## It learns how you work

Tell it how you like something done and it remembers. It also picks up habits and misheard words on its own as you use it. Everything it keeps is plain text in `Shaurya Fall Training` in your user folder: `Rules.txt` and `Words.txt`. Choose **Open my training folder** in the pill's menu to read, edit or delete any line. The lines are part of what Claude is told; the AI model itself is not retrained. Passwords, codes and anything about a person marked private are never saved there.
