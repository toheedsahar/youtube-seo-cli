# YouTube SEO Pipeline

Command-line tool and small local web dashboard for YouTube keyword research, competition checks and metadata scoring.

## Commands

```
python cli.py research "python tutorial" --niche "Programming"
python cli.py compete "ethical hacking course 2026"
python cli.py optimize --topic "Etsy dropshipping guide" --niche "Digital Marketing"
python cli.py score --title "..." --description "..." --tags "tag1,tag2,tag3"
python cli.py trends --niche "Cyber Security"
python cli.py full "dropshipping etsy" --niche "Digital Marketing"
python cli.py serve --port 46404
```

## How the score works

`python cli.py score` rates a title, description and tag list from 0 to 100. Six parts are weighted: title 25%, description 25%, tags 20%, thumbnail 10%, engagement 10%, freshness 10% (weights live in `config.py`). The result is a letter grade (A+ from 90, A from 80, B from 70, C from 60, D from 50, F below) plus a list of plain tips such as "Title too short" or "Keyword stuffing detected".

The scorer runs offline. Only the optional tag check against YouTube Suggest needs an API key.

## Setup

1. Python 3.10+ and `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and add your own keys. One or more YouTube Data API v3 keys are required (`YT_API_KEYS`, comma separated). `OPENAI_API_KEY` is optional.
3. Run any command above. Results are cached in a local SQLite file (`seo_cache.db`), which is never committed.

Each YouTube key has a daily quota; a `search.list` call costs 100 units. The tool switches to the next key when one is nearly used up.

## Tests

```
pip install pytest
python -m pytest -q
```

The tests cover the scorer (weights, grade boundaries, keyword and thumbnail checks) and run on every push.

## Licence

MIT
