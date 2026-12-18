FROM python:3-slim

LABEL org.opencontainers.image.source="https://github.com/pklinkov/mail2ntfy" \
      org.opencontainers.image.licenses="GPL-3.0-only"

WORKDIR /app

COPY mail2ntfy.py templates.yaml LICENSE ./

RUN pip install --no-cache-dir requests PyYAML

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import os; os.kill(1, 0)"

CMD ["python3", "mail2ntfy.py"]