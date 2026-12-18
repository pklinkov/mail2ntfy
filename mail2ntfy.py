import imaplib
import email
import requests
import os
import sys
import logging
import signal
import email.policy
import re
import yaml
from pathlib import Path

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("mail2ntfy")


def handle_shutdown(signum, frame):
    """Log a shutdown signal and terminate the process successfully.

    Args:
        signum: Numeric signal received by the process.
        frame: Current stack frame supplied by the signal handler.
    """
    logger.info("Received %s, shutting down", signal.Signals(signum).name)
    sys.exit(0)


def required_env(name):
    """Return a required environment variable or terminate the process.

    Args:
        name: Name of the environment variable to read.

    Returns:
        The non-empty environment variable value.

    Raises:
        SystemExit: If the environment variable is missing or empty.
    """
    value = os.environ.get(name)
    if not value:
        logger.error("Missing required environment variable: %s", name)
        sys.exit(1)
    return value


def optional_positive_int_env(name, default):
    """Read a positive integer environment variable.

    Args:
        name: Name of the environment variable to read.
        default: Integer value used when the variable is not set.

    Returns:
        The parsed positive integer.

    Raises:
        SystemExit: If the value is not an integer or is not greater than zero.
    """
    raw_value = os.environ.get(name, str(default))
    try:
        value = int(raw_value)
    except ValueError:
        logger.error("Environment variable %s must be an integer: %s", name, raw_value)
        sys.exit(1)

    if value <= 0:
        logger.error("Environment variable %s must be greater than zero", name)
        sys.exit(1)
    return value


def load_templates(path):
    """Load and validate notification templates from a YAML file.

    Args:
        path: Path to the YAML template file.

    Returns:
        A list of tuples containing subject, compiled regex, and replacement.

    Raises:
        SystemExit: If the file cannot be read or contains invalid templates.
    """
    templates = []
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        logger.error("Unable to load templates from %s: %s", path, error)
        sys.exit(1)

    if config is None:
        config = []
    if not isinstance(config, list):
        logger.error("Templates file must contain a YAML list")
        sys.exit(1)

    for index, entry in enumerate(config, 1):
        if not isinstance(entry, dict):
            logger.error("Template %d must be a mapping", index)
            sys.exit(1)

        subject = entry.get("subject")
        pattern = entry.get("regex")
        replacement = entry.get("replacement")
        if not isinstance(subject, str) or not isinstance(pattern, str) or not isinstance(replacement, str):
            logger.error("Template %d requires string subject, regex, and replacement values", index)
            sys.exit(1)

        try:
            compiled_pattern = re.compile(pattern)
        except re.error as error:
            logger.error("Invalid regex in template %d: %s", index, error)
            sys.exit(1)

        templates.append((subject, compiled_pattern, replacement))
    logger.info("Loaded %d templates from %s", len(templates), path)
    return templates


IMAP_SERVER = required_env("IMAP_SERVER")
EMAIL_USER = required_env("EMAIL_USER")
EMAIL_PASSWORD = required_env("EMAIL_PASSWORD")
NTFY_URL = required_env("NTFY_URL")
NTFY_TOKEN = os.environ.get("NTFY_TOKEN")
MAIL2NTFY_PSK = os.environ.get("MAIL2NTFY_PSK")
IMAP_IDLE_TIMEOUT = optional_positive_int_env("IMAP_IDLE_TIMEOUT", 180)
TEMPLATES = load_templates(Path(__file__).with_name("templates.yaml"))

signal.signal(signal.SIGINT, handle_shutdown)
signal.signal(signal.SIGTERM, handle_shutdown)
logger.info("mail2ntfy started")

while True:
    mail = imaplib.IMAP4_SSL(IMAP_SERVER)
    mail.login(EMAIL_USER, EMAIL_PASSWORD)
    mail.select("inbox")

    while True:
        logger.info("Checking inbox for unseen alerts")
        status, messages = mail.search(None, '(UNSEEN)')
        message_numbers = messages[0].split()
        logger.info("Found %d unseen alerts", len(message_numbers))

        for num in message_numbers:
            _, data = mail.fetch(num, "(RFC822)")
            msg = email.message_from_bytes(data[0][1], policy=email.policy.default)
            #logger.debug("Email message:\n%s", msg.get_body(preferencelist=("plain", "html")).get_content())
            subject = str(msg["Subject"])
            if MAIL2NTFY_PSK:
                psk_marker = f"PSK: {MAIL2NTFY_PSK}"
                if psk_marker not in subject:
                    logger.debug("Skipping message without matching PSK marker")
                    continue
                subject = subject.replace(psk_marker, "", 1).strip()

            body = " ".join(
                msg.get_body(preferencelist=("plain", "html")).get_content().splitlines()
            )
            for template_subject, pattern, replacement in TEMPLATES:
                if subject == template_subject:
                    body = pattern.sub(replacement, body)
                    break

            subject = subject[:256]
            headers = {
                "Title": subject.encode("utf-8"),
                "Priority": "high",
                "Tags": "warning",
            }
            if NTFY_TOKEN:
                headers["Authorization"] = f"Bearer {NTFY_TOKEN}"

            requests.post(
                NTFY_URL,
                data=f"Alert: {body}".encode("utf-8"),
                headers=headers,
                timeout=10,
            )
            logger.info("Published ntfy alert")

        logger.info("Waiting for inbox updates (IDLE timeout: %d seconds)", IMAP_IDLE_TIMEOUT)
        responses = []
        with mail.idle(duration=IMAP_IDLE_TIMEOUT) as idler:
            for response in idler:
                responses.append(response)
                break

        if not responses:
            logger.info("IMAP IDLE timeout reached")
            break

    mail.logout()
