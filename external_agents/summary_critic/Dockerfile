# Summary critic — external A2A agent.
# Local:  docker build -t summary-critic . && docker run -p 8010:8010 --env-file .env summary-critic
# Hugging Face Space (sdk: docker): listens on PORT=7860, see README.md.
FROM python:3.15.2-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8010

# Hugging Face runs containers as UID 1000.
RUN useradd -m -u 1000 user
WORKDIR /home/user/app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user critic_agent.py .
USER user

EXPOSE 8010 7860
# exec: uvicorn ersetzt die Shell und bekommt SIGTERM direkt (sauberes Beenden,
# z. B. beim Herunterskalieren als Sidecar auf Cloud Run).
CMD ["sh", "-c", "exec uvicorn critic_agent:app --host 0.0.0.0 --port ${PORT}"]
