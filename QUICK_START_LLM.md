# Gmail Downloader - LLM Quick Start Guide

## 🚀 Get Started in 5 Minutes

This guide shows you how to quickly download and prepare Gmail data for LLM analysis.

---

## Setup

```bash
# 1. Set up account (already done if using ~/.gmail-accounts/)
python ~/.gmail-accounts/account_manager.py list

# 2. Setup project
python ~/.gmail-accounts/account_manager.py setup <account-name> .

# 3. Copy gmail_client.py to your project
cp /path/to/gmail-downloader/gmail_client.py .
```

---

## Basic Usage

### Download a Single Email (LLM-Optimized)

```python
from gmail_client import GmailClient

client = GmailClient()
client.authenticate()

# LLM-optimized download with all features enabled
filepath = client.download_message_llm_optimized('message_id_here')
```

**Result**: JSON with:
- ✅ Cleaned HTML (56% smaller)
- ✅ Extracted links
- ✅ Base64 images (if any)
- ✅ Token estimation

---

## Download a Conversation Thread

### Perfect for understanding email conversations!

```python
from gmail_client import GmailClient

client = GmailClient()
client.authenticate()

# Download entire thread in chronological order
saved_files = client.download_thread(
    thread_id='your_thread_id',
    llm_optimized=True
)

# Result: List of JSON files in conversation order
# [message1.json, message2.json, message3.json, ...]
```

**What you get**:
- Messages in chronological order
- Thread context (position 1/5, 2/5, etc.)
- All message IDs linked
- Complete conversation flow

---

## Search and Download

### Find specific emails and download them

```python
from gmail_client import GmailClient

client = GmailClient()
client.authenticate()

# Search with Gmail query syntax
messages = client.search_messages(
    query='from:important@company.com has:attachment after:2024/11/01',
    max_results=10
)

# Download with LLM optimizations
for msg in messages:
    msg_id = msg['id']
    filepath = client.download_message_llm_optimized(msg_id)
    print(f"✓ Downloaded: {filepath}")
```

**Common queries**:
- `is:unread` - Unread emails
- `from:user@example.com` - From specific sender
- `subject:"project update"` - By subject
- `has:attachment` - Emails with attachments
- `after:2024/11/01` - Date range
- `is:starred` - Starred emails

---

## Feed to LLM

### Prepare email data for Claude, GPT-4, etc.

```python
import json
from gmail_client import GmailClient

client = GmailClient()
client.authenticate()

# Download thread
thread_id = 'your_thread_id'
saved_files = client.download_thread(thread_id, llm_optimized=True)

# Load and prepare for LLM
conversation = []
for filepath in saved_files:
    with open(filepath, 'r') as f:
        email = json.load(f)

    conversation.append({
        'position': email['thread_context']['position'],
        'from': email['from'],
        'date': email['date'],
        'subject': email['subject'],
        'body': email['body']['text'],
        'links': [link['url'] for link in email.get('extracted_links', [])],
        'estimated_tokens': email['estimated_tokens']
    })

# Create prompt
prompt = f"""
Analyze this email conversation and provide:
1. Summary
2. Key decisions
3. Action items

Conversation ({len(conversation)} messages):
{json.dumps(conversation, indent=2)}
"""

# Send to your LLM
# response = your_llm_api(prompt)
```

---

## Common Patterns

### Pattern 1: Daily Email Summary

```python
from gmail_client import GmailClient
from datetime import datetime, timedelta

client = GmailClient()
client.authenticate()

# Get emails from last 24 hours
yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y/%m/%d')
messages = client.search_messages(
    query=f'in:inbox after:{yesterday}',
    max_results=50
)

# Download and analyze
for msg in messages:
    filepath = client.download_message_llm_optimized(msg['id'])
    # Feed to LLM for summarization
```

### Pattern 2: Meeting Link Extraction

```python
from gmail_client import GmailClient
import json

client = GmailClient()
client.authenticate()

# Search for calendar invites
messages = client.search_messages(
    query='subject:invitation',
    max_results=20
)

# Extract all meeting links
meeting_links = []
for msg in messages:
    filepath = client.download_message_llm_optimized(msg['id'])

    with open(filepath, 'r') as f:
        email = json.load(f)

    # Get meet/zoom/teams links
    for link in email.get('extracted_links', []):
        if any(domain in link['url'] for domain in ['meet.google.com', 'zoom.us', 'teams.microsoft.com']):
            meeting_links.append({
                'subject': email['subject'],
                'link': link['url'],
                'date': email['date']
            })

print(f"Found {len(meeting_links)} meeting links")
```

### Pattern 3: Attachment Analysis

```python
from gmail_client import GmailClient
import json

client = GmailClient()
client.authenticate()

# Find emails with attachments
messages = client.search_messages(
    query='has:attachment',
    max_results=10
)

# Download and check what attachments exist
for msg in messages:
    filepath = client.download_message_llm_optimized(msg['id'])

    with open(filepath, 'r') as f:
        email = json.load(f)

    if email['attachments']:
        print(f"\\nEmail: {email['subject']}")
        for att in email['attachments']:
            print(f"  - {att['filename']} ({att['mimeType']}, {att['size']} bytes)")
```

---

## LLM Optimization Options

### Control What Gets Optimized

```python
filepath = client.download_message_llm_optimized(
    message_id,
    download_attachments=True,  # Download files?
    embed_images=True,           # Base64 encode for vision models?
    extract_links=True,          # Extract URLs to array?
    clean_html=True             # Remove tracking pixels/noise?
)
```

**Recommendations**:
- **Always use** `extract_links=True` and `clean_html=True`
- **Enable** `embed_images=True` if using Claude Code (vision) or GPT-4V
- **Disable** `download_attachments=False` if you only need text

---

## Token Management

### Estimate Context Window Usage

```python
import json

with open('msg_xxx.json', 'r') as f:
    email = json.load(f)

print(f"Estimated tokens: {email['estimated_tokens']}")
print(f"HTML reduction: {email.get('html_size_reduction', 'N/A')}")

# Decision making
if email['estimated_tokens'] > 5000:
    print("⚠️ Large email, consider summarizing first")
else:
    print("✓ Fits comfortably in context window")
```

---

## Vision Model Usage

### Use with Claude Code or GPT-4V

```python
import json

# Download with embedded images
filepath = client.download_message_llm_optimized(
    message_id,
    embed_images=True
)

# Load email
with open(filepath, 'r') as f:
    email = json.load(f)

# Check for inline images
if 'inline_images' in email:
    for img in email['inline_images']:
        print(f"Image: {img['filename']}")
        print(f"  Size: {img['data_size_kb']:.1f} KB")
        print(f"  Data URI: {img['data_uri'][:50]}...")

        # Send to vision model
        # response = vision_llm.analyze(img['data_uri'])
```

---

## Troubleshooting

### Common Issues

**Issue**: "Not authenticated"
```python
# Solution: Call authenticate() first
client = GmailClient()
client.authenticate()  # Opens browser for OAuth
```

**Issue**: No messages found
```python
# Solution: Check your query syntax
messages = client.list_messages(query='is:inbox', max_results=10)
print(f"Found {len(messages)} messages")
```

**Issue**: Large image files
```python
# Solution: Disable image embedding for large attachments
filepath = client.download_message_llm_optimized(
    message_id,
    embed_images=False  # Keep as separate files
)
```

---

## Advanced: Custom Processing

### Process Multiple Threads in Parallel

```python
from concurrent.futures import ThreadPoolExecutor
from gmail_client import GmailClient

def download_thread_worker(thread_id):
    client = GmailClient()
    client.authenticate()
    return client.download_thread(thread_id, llm_optimized=True)

thread_ids = ['thread1', 'thread2', 'thread3']

with ThreadPoolExecutor(max_workers=3) as executor:
    results = executor.map(download_thread_worker, thread_ids)

for thread_files in results:
    print(f"Downloaded {len(thread_files)} messages")
```

---

## Next Steps

1. **Explore** the full test results in `LLM_OPTIMIZATION_SUMMARY.md`
2. **Customize** the optimization flags for your use case
3. **Integrate** with your LLM API (Claude, GPT-4, Gemini, etc.)
4. **Monitor** token usage and adjust queries accordingly

---

## 📚 Additional Resources

- **Full Documentation**: See `LLM_OPTIMIZATION_SUMMARY.md`
- **Source Code**: `gmail_client.py` (lines 386-752 for LLM methods)
- **Gmail Search**: https://support.google.com/mail/answer/7190
- **Account Manager**: `~/.gmail-accounts/README.md`

---

## 💡 Pro Tips

1. **Start small**: Test with 5-10 emails before bulk downloads
2. **Use threads**: Always use `download_thread()` for conversations
3. **Estimate tokens**: Check token counts before sending to LLM
4. **Clean HTML**: Always enable `clean_html=True` to save tokens
5. **Cache results**: Downloaded JSON files are reusable

---

**Happy LLM Context Building! 🚀**
