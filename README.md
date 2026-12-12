# llm-model-lock

`llm-model-lock` is a Python CLI that locks OpenAI, Anthropic and Gemini model IDs and fails CI before a model retires.

Your code says `gpt-4.1` or `gemini-flash-latest`, but the provider decides what that name serves and when it stops working. Nothing in your repository records it, so the first sign is a failed request in production.

This tool works like a package lockfile:

1. It finds the model IDs in your code.
2. It asks each provider what they point to and when they retire, and writes that to `llm.lock`.
3. In CI, it fails when a model is about to retire, is gone, or now points somewhere else.

## Install

```bash
pip install git+https://github.com/NHTanvir/llm-model-lock
```

Python 3.11+, no dependencies.

## License

MIT
