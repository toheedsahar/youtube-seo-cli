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

## Setup

1. Python 3.10+ and `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and add your own keys. One or more YouTube Data API v3 keys are required (`YT_API_KEYS`, comma separated). `OPENAI_API_KEY` is optional.
3. Run any command above. Results are cached in a local SQLite file (`seo_cache.db`), which is never committed.

Each YouTube key has a daily quota; a `search.list` call costs 100 units. The tool switches to the next key when one is nearly used up.

## Licence

MIT
