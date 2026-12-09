import os

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "25"))
STRIPE_API_KEY = os.environ["STRIPE_API_KEY"]