# ScreenMind AI

Run `python main.py` from the project environment to start ScreenMind AI.

The native PySide6 interface uses a Cyber Serif workspace: a focused tool and
permissions rail beside a dedicated conversation pane, deep-black glass
surfaces, Newsreader display headings, Inter body text, Space Grotesk metadata,
and restrained emerald accents. These open-licensed fonts are bundled in
`assets/fonts` and loaded by Qt at startup. The ambient background includes a
soft cursor-following spotlight and gently animated details.

The interface retains ScreenMind's existing chat, screen-analysis, PC-control,
voice, and file-attachment workflows. Primary actions use native animated
light-beam borders; their animation continues while an action is processing.
The React example is adapted as a native Qt widget, so no React runtime or
additional UI packages are required.

The client automatically ranks free models by request type: Nemotron Super VL
for screenshots and other images, Flint 1.1 for coding tasks, and OpenRouter's
free router for general questions. It tries the remaining free models when a
model request fails. `MODELS` entries that are not `openrouter/free` or a
`:free` model ID are ignored. Free-tier account quotas are shared across keys,
so a `free-models-per-min` limit requires waiting for the reset.

The Worker tries the OpenRouter secrets `SCREEN-MIND-AI-1` and
`SCREENMIND_AI_3` in order, then tries `BYTEZ_API_KEY`. Each failed key moves
to the next provider. Bytez uses open Qwen models by default: `Qwen/Qwen3-4B`
for text and `Qwen/Qwen2.5-VL-7B-Instruct` for images. Set the non-secret
Worker variables `BYTEZ_MODEL` or `BYTEZ_VISION_MODEL` to choose other models
from your Bytez catalog. Only secrets bound in the deployed Worker environment
are used; local code cannot verify their values.
