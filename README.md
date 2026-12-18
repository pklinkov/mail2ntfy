# mail2ntfy

`mail2ntfy` monitors an IMAP inbox for unseen messages and publishes matching
alerts to an ntfy topic. It uses IMAP IDLE to react to new mail without a
fixed polling interval.

## But Why?
- Because
- Old router can only send smtp emails. So to integrate with Selfhosted ntfy and
and to impose simple filtering and templating with regex there needed to be a middleware.
- Test writing with AI
- Fun to write

## 

## Requirements

- Python 3
- `requests`
- `PyYAML`

Install the Python dependencies:

```bash
python3 -m pip install requests PyYAML
```

## Configuration

Configuration is read from environment variables.

### Required variables

| Variable | Description |
| --- | --- |
| `IMAP_SERVER` | IMAP server hostname, without a URL scheme |
| `EMAIL_USER` | IMAP account username |
| `EMAIL_PASSWORD` | IMAP account password |
| `NTFY_URL` | Full ntfy topic URL |

### Optional variables

| Variable | Default | Description |
| --- | --- | --- |
| `NTFY_TOKEN` | unset | ntfy bearer token. When set, it is sent in the `Authorization` header |
| `MAIL2NTFY_PSK` | unset | Subject marker value. When set, only subjects containing `PSK: <value>` are processed |
| `IMAP_IDLE_TIMEOUT` | `180` | Positive integer number of seconds spent waiting in IMAP IDLE |
| `LOG_LEVEL` | `INFO` | Python logging level, such as `DEBUG`, `INFO`, or `WARNING` |

Example environment:

```bash
export IMAP_SERVER="mail.example.com"
export EMAIL_USER="alerts@example.com"
export EMAIL_PASSWORD="app-password"
export NTFY_URL="https://ntfy.example.com/alerts"
export NTFY_TOKEN="ntfy-token"
export MAIL2NTFY_PSK="secret"
export IMAP_IDLE_TIMEOUT="180"
export LOG_LEVEL="INFO"
```

The script exits with status `1` when a required variable is missing or empty,
or when `IMAP_IDLE_TIMEOUT` is not a positive integer.

## Running

Run the script from the project directory:

```bash
python3 mail2ntfy.py
```

Press Ctrl+C to stop it. The script also handles SIGTERM, which allows
`docker stop` to shut it down cleanly.

For debug logging:

```bash
LOG_LEVEL=DEBUG python3 mail2ntfy.py
```

## Message processing

The script:

1. Connects to the IMAP server with SSL.
2. Searches the inbox for unseen messages.
3. Parses each message with the standard library `email` module.
4. If `MAIL2NTFY_PSK` is set, requires `PSK: <MAIL2NTFY_PSK>` in the subject.
   The marker is removed before further processing.
5. Extracts the plain-text or HTML email body and joins its lines into one string.
6. Applies a matching template to the body.
7. Sends the result to ntfy.

The subject is used as the ntfy `Title` header and is limited to 256 characters.
The request body is formatted as `Alert: <formatted body>`.

The ntfy request includes `Authorization: Bearer <NTFY_TOKEN>` only when
`NTFY_TOKEN` is set.

## Templates

Templates are read from `templates.yaml`, which must be located next to
`mail2ntfy.py`.

The file is a YAML list. Each entry contains:

- `subject`: exact subject to match after removing the optional PSK marker
- `regex`: Python regular expression applied to the email body
- `replacement`: replacement string used by `re.sub()`

Example:

```yaml
- subject: "Änderungsnotiz - Anmeldung"
  regex: '^(?=.*Benutzer &quot;(?P<user>[^&]*)&quot;)(?=.*IP-Adresse (?P<ip>[0-9.]+)).*$'
  replacement: 'User \g<user> logged in from \g<ip>'
```

The regex may contain `=` without special parsing because the YAML structure
separates the fields. Python named capture references such as `\g<user>` and
numbered references such as `\1` can be used in `replacement`.

The template regex is applied only when the subject exactly matches `subject`.
The first matching template is used.

## Docker
Build the image with
```bash
docker built -n mail2ntfy .
```

Run it with environment variables:

```bash
docker run --rm \
  -e IMAP_SERVER="mail.example.com" \
  -e EMAIL_USER="alerts@example.com" \
  -e EMAIL_PASSWORD="app-password" \
  -e NTFY_URL="https://ntfy.example.com/alerts" \
  -e NTFY_TOKEN="ntfy-token" \
  ghcr.io/pklinkov/mail2ntfy:latest
```

there is also an example [compose.yaml](compose.yaml)

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE).
