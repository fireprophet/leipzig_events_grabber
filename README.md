# Leipzig Events Grabber

Telegram bot for extracting event information from poster images using LLM and publishing formatted posts to channels.

## Features

- 📸 Image processing with LLM (Claude/GPT-4V)
- 🤖 Interactive Telegram bot interface
- 📝 Admin workflow for event data validation
- 📅 Google Calendar integration
- 🏗️ Clean Architecture + CQRS

## Quick Start

1. **Setup environment:**
```bash
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# or venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

2. **Start services:**
```bash
docker-compose up -d postgres redis
```

3. **Configure environment:**
```bash
cp .env.example .env
# Edit .env with your tokens
```

4. **Run migrations:**
```bash
alembic upgrade head
```

5. **Initialize database:**
```bash
python migrations/manage.py init
```

6. **Start bot:**
```bash
python main.py
```

## Architecture

```
src/
├── domain/          # Business logic
├── application/     # Use cases & CQRS
├── infrastructure/  # External services
└── presentation/    # Telegram handlers
```

## Setup Instructions

### 1. Prerequisites
- Python 3.8+
- PostgreSQL database
- Redis server
- Telegram Bot Token (from @BotFather)
- Claude or OpenAI API key

### 2. Telegram Bot Setup
1. Create bot via @BotFather
2. Get bot token
3. Create/get your channel
4. Add bot as admin to channel
5. Get channel ID (usually starts with @)

### 3. Configuration
Copy `.env.example` to `.env` and fill required values:

**Required variables:**
- `TELEGRAM_BOT_TOKEN` - from @BotFather  
- `TELEGRAM_CHANNEL_ID` - your channel ID
- `DATABASE_URL` - PostgreSQL connection string
- `REDIS_URL` - Redis connection string
- `CLAUDE_API_KEY` or `OPENAI_API_KEY` - LLM API key

### 4. Usage
1. Send `/start` to your bot
2. Send photo of event poster
3. Edit extracted data if needed
4. Preview and publish to channel

## Development

Install dev dependencies:
```bash
pip install -r requirements-dev.txt
```

Run tests:
```bash
source venv/bin/activate
python -m pytest tests/unit/ -v
```

## Troubleshooting

**Bot doesn't respond:**
- Check bot token is correct
- Ensure you're admin of the channel
- Check logs in `logs/bot.log`

**LLM extraction fails:**
- Verify API keys are valid
- Check image quality and text clarity
- Review Langfuse traces if configured