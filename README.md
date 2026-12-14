# Telegram reservation bot

Files: bot.py, requirements.txt, Dockerfile, Procfile, .env.example

## Config (environment variables)
Copy .env.example to .env and fill it in (or set the variables in your host's panel):
BOT_TOKEN, SUPABASE_URL, SUPABASE_KEY (service_role), ADMIN_ID, CARD_NUMBER
Optional: INFO_USERNAME, CARD_OWNER, PRICE_CONSULT, PRICE_ARABIC

## Run
- Plain server:  pip install -r requirements.txt && python bot.py
- Docker:        docker build -t resbot . && docker run -d --restart=always --env-file .env resbot
- PaaS (Railway/Render/Koyeb...): deploy as a *worker* (start command: python bot.py), set env vars in the panel.

The bot uses polling: no domain, port or webhook needed. Run only ONE instance.
The server must be able to reach api.telegram.org and your Supabase URL.

## Admin commands (from ADMIN_ID account)
/addslot 1405 3 15 18:00   add a free slot
/slots                     list slots
/delslot ID                delete a free slot
