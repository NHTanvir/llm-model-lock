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

## Use it

```bash
llm-model-lock scan              # list the model IDs in your code
llm-model-lock lock              # look up new IDs and write llm.lock
llm-model-lock check             # compare code, lockfile and today's date
llm-model-lock check --online    # also ask the providers again
llm-model-lock lock --update     # accept what the providers say now
```

`lock` and `check --online` need a key for each provider you use: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, and `GEMINI_API_KEY` or `GOOGLE_API_KEY`. They only read model information, so they use no tokens. Plain `check` needs no key and no network.

| `check` result | Level |
|---|---|
| model ID is not in the lockfile | error |
| model retires within 30 days, or already did (`--fail-within`) | error |
| model retires within 90 days (`--warn-within`) | warning |
| ID now points to another model (`--online`) | error |
| provider no longer serves the model (`--online`) | error |
| locked model is no longer used | warning |

Use `--exclude 'tests/*'` to skip files and `--ignore o3` to skip a model ID. Exit codes: `0` ok, `1` problems, `2` bad input, `3` a provider could not be asked.

## GitHub Actions

Check every pull request without keys, and ask the providers once a week:

```yaml
on:
  pull_request:
  schedule:
    - cron: "0 6 * * 1"
jobs:
  models:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - run: pipx install git+https://github.com/NHTanvir/llm-model-lock@62637e96bb14094f17b7c7e514882dd7b244a207
      - if: github.event_name == 'pull_request'
        run: llm-model-lock check --format github
      - if: github.event_name == 'schedule'
        run: llm-model-lock check --online --format github
        env:
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

## Limits

- It finds IDs written as quoted text. IDs built at run time are missed.
- Gemini does not publish retirement dates in its API, so for Gemini it only notices a changed version or a missing model.
- The tests use sample answers written from the providers' docs, not live calls.

## License

MIT
