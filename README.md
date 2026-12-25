# ScreenMind AI

**Your AI-powered desktop assistant for chat, screen understanding, PC control, voice, and files.**

ScreenMind AI is a Python desktop application built with **PySide6**. It brings conversations, visual analysis, and desktop assistance into one focused workspace, with intelligent selection and fallback across free AI models.

## Features

- **AI chat:** Ask questions and work through tasks in a dedicated conversation pane.
- **Screen analysis:** Use screenshots and other images as context for AI requests.
- **PC control:** Access the application's existing computer-control workflow.
- **Voice interaction:** Interact through the existing voice workflow.
- **File attachments:** Add files to conversations.
- **Smart model routing:** Prefer different free models for vision, coding, and general questions.
- **Provider fallback:** Try other configured free models and API providers if a request fails.

## Interface

ScreenMind AI uses a native **Cyber Serif** workspace built with PySide6:

- Deep-black, glass-inspired surfaces with restrained emerald accents
- A tools and permissions rail beside a dedicated conversation pane
- **Newsreader** display headings, **Inter** body text, and **Space Grotesk** metadata
- A soft cursor-following spotlight and subtle ambient animation
- Animated light-beam borders on primary actions, including while processing

The open-licensed fonts are bundled in `assets/fonts` and loaded by Qt at startup. The interface is implemented with native Qt widgets, so **no React runtime or additional UI packages** are required for the React-inspired design.

## AI Model Selection

The client ranks free OpenRouter models by request type:

| Request type | Preferred model |
| --- | --- |
| Screenshots and images | Nemotron Super VL |
| Coding tasks | Flint 1.1 |
| General questions | `openrouter/free` |

If a model request fails, the client tries the remaining eligible free models.

Only `openrouter/free` and model IDs ending in `:free` are accepted from `MODELS`. Other entries are ignored.

> **Rate limits:** Free-tier account quotas can be shared across API keys. If you hit a `free-models-per-min` limit, switching keys will not bypass the account quota; requests must wait until the limit resets.

## Provider Fallback

The Worker attempts credentials in this order:

1. OpenRouter secret: `SCREEN-MIND-AI-1`
2. OpenRouter secret: `SCREENMIND_AI_3`
3. Bytez secret: `BYTEZ_API_KEY`

If a request fails with one configured key, the Worker moves to the next provider or key.

### Default Bytez Models

| Use | Default model |
| --- | --- |
| Text | `Qwen/Qwen3-4B` |
| Vision | `Qwen/Qwen2.5-VL-7B-Instruct` |

To choose other models available in your Bytez catalog, configure these **non-secret Worker variables**:

```env
BYTEZ_MODEL=Qwen/Qwen3-4B
BYTEZ_VISION_MODEL=Qwen/Qwen2.5-VL-7B-Instruct
```

> **Security:** Configure API keys as secrets in the deployed Worker environment. Only secrets bound to that environment are used, and local application code cannot verify their values. Never commit API keys to Git.

## Getting Started

### Requirements

- Python and the project's configured Python environment
- Project dependencies, including PySide6
- A configured Worker with the API credentials you intend to use

### Launch

From the project directory, activate your project environment and run:

```bash
python main.py
```

This launches the native ScreenMind AI interface.

## Technology

- **Python:** Desktop application logic
- **PySide6 / Qt:** Native interface and animations
- **OpenRouter:** Free-model routing
- **Bytez:** Fallback text and vision provider
- **Qwen:** Default Bytez models

## Project Goal

ScreenMind AI brings chat, screen understanding, PC control, voice, and file workflows into one desktop assistant, with a polished native interface and flexible free-model support.

---

If you find ScreenMind AI useful, consider starring the repository.
