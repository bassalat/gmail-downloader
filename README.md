# Gmail Downloader

A Python tool for downloading and managing Gmail messages using the Gmail API. Download emails with attachments, search your mailbox, and save everything in a structured, easy-to-analyze JSON format.

## Features

- **OAuth2 Authentication** - Secure authentication with automatic token refresh
- **Full Email Download** - Download complete emails with metadata, headers, body (text + HTML), and attachments
- **Advanced Search** - Use Gmail's powerful query syntax to find specific emails
- **Batch Operations** - Download multiple emails efficiently
- **Organized Storage** - Emails saved as JSON files, attachments in separate directories
- **CLI Interface** - Easy command-line interface for all operations
- **Python Module** - Import and use in your own scripts

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Up Google Cloud Credentials

You need OAuth2 credentials from Google Cloud Console:

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select existing)
3. Enable the Gmail API for your project
4. Go to "Credentials" → "Create Credentials" → "OAuth client ID"
5. Choose "Desktop app" as the application type
6. Download the credentials JSON file
7. Save it as `credentials.json` in this directory

Alternatively, copy `credentials.json.example` to `credentials.json` and fill in your credentials.

### 3. First-Time Authentication

Run the authentication command to connect your Gmail account:

```bash
python gmail_downloader.py auth
```

This will:
1. Open your browser for Google OAuth2 authorization
2. Ask you to grant read-only access to your Gmail
3. Save an access token to `token.json` for future use

The token will auto-refresh when it expires, so you only need to do this once.

## Usage

### Command Line Interface

#### Authenticate
```bash
python gmail_downloader.py auth
```

#### List Recent Emails
```bash
# List 10 most recent emails
python gmail_downloader.py list --max 10

# List with a query
python gmail_downloader.py list --query "from:example@gmail.com" --max 20
```

#### Search for Emails
```bash
# Search without downloading
python gmail_downloader.py search "has:attachment after:2024/10/01"

# Search and download immediately
python gmail_downloader.py search "from:important@example.com" --download

# Search and download without attachments
python gmail_downloader.py search "subject:invoice" --download --no-attachments
```

#### Download Specific Emails
```bash
# Download by message IDs
python gmail_downloader.py download --ids 18c5f2a3b4d1e9f0 18c5f2a3b4d1e9f1

# Download without attachments
python gmail_downloader.py download --ids 18c5f2a3b4d1e9f0 --no-attachments
```

#### Download All Emails
```bash
# Download all emails (with confirmation prompt)
python gmail_downloader.py download-all --max 1000

# Skip confirmation
python gmail_downloader.py download-all --max 500 -y

# Download all matching a query
python gmail_downloader.py download-all --query "label:important" --max 100
```

### Python Module Usage

Use the `GmailClient` class in your own scripts:

```python
from gmail_client import GmailClient

# Initialize client
client = GmailClient(
    credentials_path='credentials.json',
    token_path='token.json',
    download_dir='downloads'
)

# Authenticate
client.authenticate()

# Search for messages
messages = client.search_messages('from:example@gmail.com', max_results=50)
print(f"Found {len(messages)} messages")

# Download specific message
message_id = messages[0]['id']
json_path = client.download_message(message_id, download_attachments=True)
print(f"Saved to: {json_path}")

# Batch download
message_ids = [msg['id'] for msg in messages[:10]]
saved_files = client.batch_download(message_ids, show_progress=True)
print(f"Downloaded {len(saved_files)} emails")
```

## Gmail Query Syntax

The search functionality supports Gmail's full query syntax:

| Query | Description |
|-------|-------------|
| `from:user@example.com` | Emails from specific sender |
| `to:user@example.com` | Emails to specific recipient |
| `subject:meeting` | Emails with 'meeting' in subject |
| `has:attachment` | Emails with attachments |
| `is:unread` | Unread emails |
| `is:starred` | Starred emails |
| `after:2024/10/01` | Emails after date |
| `before:2024/10/31` | Emails before date |
| `larger:5M` | Emails larger than 5MB |
| `smaller:1M` | Emails smaller than 1MB |
| `in:inbox` | Emails in inbox |
| `label:important` | Emails with specific label |

You can combine multiple criteria:
```bash
python gmail_downloader.py search "from:boss@company.com has:attachment after:2024/10/01"
```

## Output Structure

Downloaded emails are organized as follows:

```
downloads/
├── emails/
│   ├── msg_18c5f2a3b4d1e9f0.json
│   ├── msg_18c5f2a3b4d1e9f1.json
│   └── ...
└── attachments/
    ├── 18c5f2a3b4d1e9f0/
    │   ├── document.pdf
    │   └── image.jpg
    └── 18c5f2a3b4d1e9f1/
        └── spreadsheet.xlsx
```

### Email JSON Format

Each email is saved as a JSON file with this structure:

```json
{
  "id": "18c5f2a3b4d1e9f0",
  "threadId": "18c5f2a3b4d1e9f0",
  "labelIds": ["INBOX", "IMPORTANT"],
  "snippet": "Preview of email content...",
  "internalDate": "1698765432000",
  "date": "Tue, 31 Oct 2024 14:23:52 +0000",
  "subject": "Email Subject",
  "from": "Sender Name <sender@example.com>",
  "to": "you@gmail.com",
  "cc": "cc@example.com",
  "headers": {
    "From": "Sender Name <sender@example.com>",
    "Subject": "Email Subject",
    ...
  },
  "body": {
    "text": "Plain text version...",
    "html": "<html>HTML version...</html>"
  },
  "attachments": [
    {
      "filename": "document.pdf",
      "mimeType": "application/pdf",
      "size": 245632,
      "attachmentId": "ANGjdJ8wYxK...",
      "path": "downloads/attachments/18c5f2a3b4d1e9f0/document.pdf"
    }
  ],
  "size": 246891,
  "downloaded_at": "2024-10-31T20:45:12+00:00"
}
```

## API Permissions

This tool requests **read-only** access to your Gmail (`gmail.readonly` scope). It cannot:
- Send emails
- Delete emails
- Modify emails
- Change settings

## Security Notes

- `credentials.json` - OAuth2 client credentials (can be shared safely)
- `token.json` - Your personal access token (**keep private, do not commit to git**)

Add to `.gitignore`:
```
token.json
downloads/
```

## Troubleshooting

### "Not authenticated" error
Run `python gmail_downloader.py auth` to authenticate.

### Browser doesn't open for OAuth
The script will print a URL you can copy/paste into your browser manually.

### Token expired
The token auto-refreshes. If issues persist, delete `token.json` and re-authenticate.

### Rate limiting
Gmail API has quotas. If you hit limits, the script will show an error. Wait a few minutes and try again with smaller batches.

## License

MIT License - feel free to use and modify as needed.
