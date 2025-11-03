"""
Gmail Client Module

Provides OAuth2 authentication and methods for accessing Gmail messages,
downloading emails with attachments, and searching through your mailbox.
"""

import os
import json
import base64
import pickle
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Any, Tuple
from collections import defaultdict

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError


# Gmail API scopes - readonly access to all Gmail data
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']


class GmailClient:
    """Client for interacting with Gmail API."""

    def __init__(self, credentials_path: str = None,
                 token_path: str = None,
                 download_dir: str = None):
        """
        Initialize Gmail client.

        Args:
            credentials_path: Path to OAuth2 credentials JSON file
            token_path: Path where token will be saved/loaded
            download_dir: Base directory for downloaded emails
        """
        # Check for .gmail-data directory (multi-account setup)
        gmail_data_dir = Path('.gmail-data')
        if gmail_data_dir.exists():
            self.credentials_path = credentials_path or str(gmail_data_dir / 'credentials.json')
            self.token_path = token_path or str(gmail_data_dir / 'token.json')
            self.download_dir = Path(download_dir or (gmail_data_dir / 'downloads'))
        else:
            # Fall back to old behavior
            self.credentials_path = credentials_path or 'credentials.json'
            self.token_path = token_path or 'token.json'
            self.download_dir = Path(download_dir or 'downloads')

        self.service = None
        self.creds = None

        # Create download directories
        self.emails_dir = self.download_dir / 'emails'
        self.attachments_dir = self.download_dir / 'attachments'
        self.emails_dir.mkdir(parents=True, exist_ok=True)
        self.attachments_dir.mkdir(parents=True, exist_ok=True)

    def authenticate(self) -> None:
        """
        Authenticate with Gmail API using OAuth2.

        On first run, opens browser for user authorization.
        Saves token for future use.
        """
        # Load existing token if available
        if os.path.exists(self.token_path):
            self.creds = Credentials.from_authorized_user_file(
                self.token_path, SCOPES
            )

        # Refresh or get new credentials
        if not self.creds or not self.creds.valid:
            if self.creds and self.creds.expired and self.creds.refresh_token:
                print("Refreshing access token...")
                self.creds.refresh(Request())
            else:
                print("Starting OAuth2 flow...")
                print("A browser window will open for authorization.")
                flow = InstalledAppFlow.from_client_secrets_file(
                    self.credentials_path, SCOPES
                )
                self.creds = flow.run_local_server(port=0)

            # Save credentials for next run
            with open(self.token_path, 'w') as token:
                token.write(self.creds.to_json())
            print(f"Token saved to {self.token_path}")

        # Build Gmail service
        self.service = build('gmail', 'v1', credentials=self.creds)
        print("Successfully authenticated with Gmail API")

    def list_messages(self,
                     query: str = '',
                     max_results: int = 100,
                     label_ids: Optional[List[str]] = None) -> List[Dict[str, str]]:
        """
        List messages matching criteria.

        Args:
            query: Gmail search query (e.g., 'from:user@example.com')
            max_results: Maximum number of messages to return
            label_ids: Filter by label IDs (e.g., ['INBOX', 'UNREAD'])

        Returns:
            List of message dictionaries with 'id' and 'threadId'
        """
        if not self.service:
            raise Exception("Not authenticated. Call authenticate() first.")

        try:
            messages = []
            request = self.service.users().messages().list(
                userId='me',
                q=query,
                maxResults=min(max_results, 500),
                labelIds=label_ids
            )

            while request is not None and len(messages) < max_results:
                response = request.execute()
                messages.extend(response.get('messages', []))
                request = self.service.users().messages().list_next(
                    request, response
                )

            return messages[:max_results]

        except HttpError as error:
            print(f"An error occurred: {error}")
            return []

    def get_message(self, message_id: str, format: str = 'full') -> Optional[Dict]:
        """
        Get full message details.

        Args:
            message_id: Gmail message ID
            format: Response format ('full', 'metadata', 'minimal')

        Returns:
            Message dictionary with full details
        """
        if not self.service:
            raise Exception("Not authenticated. Call authenticate() first.")

        try:
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format=format
            ).execute()
            return message

        except HttpError as error:
            print(f"An error occurred fetching message {message_id}: {error}")
            return None

    def _get_header(self, headers: List[Dict], name: str) -> str:
        """Extract header value by name."""
        for header in headers:
            if header['name'].lower() == name.lower():
                return header['value']
        return ''

    def _parse_message_body(self, payload: Dict) -> Dict[str, str]:
        """
        Parse message body from payload.

        Returns:
            Dictionary with 'text' and 'html' keys
        """
        body = {'text': '', 'html': ''}

        if 'parts' in payload:
            # Multipart message
            for part in payload['parts']:
                mime_type = part.get('mimeType', '')

                if mime_type == 'text/plain' and 'data' in part.get('body', {}):
                    body['text'] = base64.urlsafe_b64decode(
                        part['body']['data']
                    ).decode('utf-8', errors='ignore')

                elif mime_type == 'text/html' and 'data' in part.get('body', {}):
                    body['html'] = base64.urlsafe_b64decode(
                        part['body']['data']
                    ).decode('utf-8', errors='ignore')

                elif 'parts' in part:
                    # Nested parts (e.g., multipart/alternative)
                    nested = self._parse_message_body(part)
                    if nested['text']:
                        body['text'] = nested['text']
                    if nested['html']:
                        body['html'] = nested['html']

        else:
            # Single part message
            if 'data' in payload.get('body', {}):
                mime_type = payload.get('mimeType', '')
                decoded = base64.urlsafe_b64decode(
                    payload['body']['data']
                ).decode('utf-8', errors='ignore')

                if mime_type == 'text/plain':
                    body['text'] = decoded
                elif mime_type == 'text/html':
                    body['html'] = decoded

        return body

    def _get_attachments(self, message_id: str, payload: Dict) -> List[Dict]:
        """
        Extract attachment metadata from message payload.

        Returns:
            List of attachment dictionaries
        """
        attachments = []

        if 'parts' in payload:
            for part in payload['parts']:
                if part.get('filename'):
                    attachment = {
                        'filename': part['filename'],
                        'mimeType': part.get('mimeType', 'application/octet-stream'),
                        'size': part['body'].get('size', 0),
                        'attachmentId': part['body'].get('attachmentId', ''),
                    }
                    attachments.append(attachment)

                # Check nested parts
                elif 'parts' in part:
                    attachments.extend(self._get_attachments(message_id, part))

        return attachments

    def _download_attachment(self, message_id: str, attachment_id: str,
                           filename: str, email_dir: Path) -> str:
        """
        Download a single attachment.

        Returns:
            Path to downloaded file
        """
        try:
            attachment = self.service.users().messages().attachments().get(
                userId='me',
                messageId=message_id,
                id=attachment_id
            ).execute()

            data = base64.urlsafe_b64decode(attachment['data'])

            # Save to email-specific directory
            filepath = email_dir / filename
            with open(filepath, 'wb') as f:
                f.write(data)

            return str(filepath)

        except HttpError as error:
            print(f"Error downloading attachment {filename}: {error}")
            return ''

    def download_message(self, message_id: str,
                        download_attachments: bool = True) -> Optional[str]:
        """
        Download complete message with metadata and optional attachments.

        Args:
            message_id: Gmail message ID
            download_attachments: Whether to download attachments

        Returns:
            Path to saved JSON file, or None on error
        """
        message = self.get_message(message_id, format='full')
        if not message:
            return None

        try:
            headers = message['payload']['headers']

            # Parse message data
            email_data = {
                'id': message['id'],
                'threadId': message['threadId'],
                'labelIds': message.get('labelIds', []),
                'snippet': message.get('snippet', ''),
                'internalDate': message.get('internalDate', ''),
                'date': self._get_header(headers, 'Date'),
                'subject': self._get_header(headers, 'Subject'),
                'from': self._get_header(headers, 'From'),
                'to': self._get_header(headers, 'To'),
                'cc': self._get_header(headers, 'Cc'),
                'headers': {h['name']: h['value'] for h in headers},
                'body': self._parse_message_body(message['payload']),
                'attachments': [],
                'size': message.get('sizeEstimate', 0),
                'downloaded_at': datetime.now().isoformat()
            }

            # Handle attachments
            attachments = self._get_attachments(message_id, message['payload'])
            if attachments and download_attachments:
                # Create email-specific attachment directory
                email_att_dir = self.attachments_dir / message_id
                email_att_dir.mkdir(exist_ok=True)

                for att in attachments:
                    print(f"  Downloading attachment: {att['filename']}")
                    filepath = self._download_attachment(
                        message_id,
                        att['attachmentId'],
                        att['filename'],
                        email_att_dir
                    )
                    att['path'] = filepath
                    email_data['attachments'].append(att)

            # Save email JSON
            json_path = self.emails_dir / f"msg_{message_id}.json"
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(email_data, f, indent=2, ensure_ascii=False)

            return str(json_path)

        except Exception as error:
            print(f"Error processing message {message_id}: {error}")
            return None

    def search_messages(self, query: str, max_results: int = 100) -> List[Dict]:
        """
        Search for messages using Gmail query syntax.

        Examples:
            - 'from:user@example.com'
            - 'subject:meeting after:2024/10/01'
            - 'has:attachment larger:5M'
            - 'is:unread in:inbox'

        Args:
            query: Gmail search query
            max_results: Maximum number of results

        Returns:
            List of matching messages
        """
        return self.list_messages(query=query, max_results=max_results)

    def batch_download(self, message_ids: List[str],
                      download_attachments: bool = True,
                      show_progress: bool = True) -> List[str]:
        """
        Download multiple messages.

        Args:
            message_ids: List of message IDs to download
            download_attachments: Whether to download attachments
            show_progress: Show progress during download

        Returns:
            List of paths to saved JSON files
        """
        saved_files = []
        total = len(message_ids)

        for i, msg_id in enumerate(message_ids, 1):
            if show_progress:
                print(f"[{i}/{total}] Downloading message {msg_id}...")

            filepath = self.download_message(msg_id, download_attachments)
            if filepath:
                saved_files.append(filepath)

        return saved_files

    # ===== LLM-OPTIMIZED METHODS =====

    def _extract_links(self, text: str, html: str) -> List[Dict[str, str]]:
        """
        Extract and deduplicate URLs from email text and HTML.

        Returns:
            List of link dictionaries with 'url', 'text', and 'source' keys
        """
        links = []
        seen_urls = set()

        # Extract from HTML (with anchor text)
        if html:
            # Pattern: <a href="url">text</a>
            html_links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, re.IGNORECASE | re.DOTALL)
            for url, anchor_text in html_links:
                # Skip mailto links for now (can be included if needed)
                if url.startswith('mailto:'):
                    continue
                if url not in seen_urls:
                    seen_urls.add(url)
                    # Clean anchor text (remove HTML tags)
                    clean_text = re.sub(r'<[^>]+>', '', anchor_text).strip()
                    links.append({
                        'url': url,
                        'text': clean_text[:100] if clean_text else url,
                        'source': 'html'
                    })

        # Extract from plain text
        if text:
            text_urls = re.findall(r'https?://[^\s<>"\']+', text)
            for url in text_urls:
                if url not in seen_urls:
                    seen_urls.add(url)
                    links.append({
                        'url': url,
                        'text': url,
                        'source': 'text'
                    })

        return links

    def _clean_html(self, html: str) -> str:
        """
        Clean HTML by removing tracking pixels, excessive styles, and noise.

        Returns:
            Cleaned HTML string
        """
        if not html:
            return ''

        cleaned = html

        # Remove style tags and their contents
        cleaned = re.sub(r'<style[^>]*>.*?</style>', '', cleaned, flags=re.DOTALL | re.IGNORECASE)

        # Remove script tags
        cleaned = re.sub(r'<script[^>]*>.*?</script>', '', cleaned, flags=re.DOTALL | re.IGNORECASE)

        # Remove comments
        cleaned = re.sub(r'<!--.*?-->', '', cleaned, flags=re.DOTALL)

        # Remove inline styles (but keep the elements)
        cleaned = re.sub(r'\s+style="[^"]*"', '', cleaned)
        cleaned = re.sub(r'\s+style=\'[^\']*\'', '', cleaned)

        # Remove tracking pixels (1x1 images)
        cleaned = re.sub(r'<img[^>]*(?:width|height)=["\']1(?:px)?["\'][^>]*>', '', cleaned, flags=re.IGNORECASE)

        # Remove empty class and id attributes
        cleaned = re.sub(r'\s+class=""', '', cleaned)
        cleaned = re.sub(r'\s+id=""', '', cleaned)

        # Clean up excessive whitespace
        cleaned = re.sub(r'\n\s*\n', '\n', cleaned)
        cleaned = re.sub(r'  +', ' ', cleaned)

        return cleaned.strip()

    def _embed_inline_images(self, message_id: str, html: str, attachments: List[Dict]) -> Tuple[str, List[Dict]]:
        """
        Embed inline images as Base64 data URIs in HTML and add to JSON.

        Args:
            message_id: Gmail message ID
            html: HTML content with cid: references
            attachments: List of attachment dictionaries

        Returns:
            Tuple of (modified HTML with data URIs, list of inline image dicts for JSON)
        """
        if not html or not attachments:
            return html, []

        inline_images = []
        modified_html = html

        for att in attachments:
            # Check if attachment is an image
            if not att.get('mimeType', '').startswith('image/'):
                continue

            filepath = att.get('path', '')
            if not filepath or not os.path.exists(filepath):
                continue

            try:
                # Read image file
                with open(filepath, 'rb') as f:
                    image_data = f.read()

                # Base64 encode
                b64_data = base64.b64encode(image_data).decode('utf-8')
                data_uri = f"data:{att['mimeType']};base64,{b64_data}"

                # Store for JSON
                inline_images.append({
                    'filename': att['filename'],
                    'mimeType': att['mimeType'],
                    'size': att['size'],
                    'data_uri': data_uri,
                    'data_size_kb': len(b64_data) / 1024
                })

                # Replace cid: references in HTML
                # Pattern: src="cid:filename@..."
                filename = att['filename']
                cid_pattern = rf'src="cid:[^"]*{re.escape(filename.split(".")[0])}[^"]*"'
                modified_html = re.sub(cid_pattern, f'src="{data_uri}"', modified_html, flags=re.IGNORECASE)

            except Exception as e:
                print(f"  Warning: Could not embed image {att['filename']}: {e}")

        return modified_html, inline_images

    def _estimate_tokens(self, email_data: Dict) -> int:
        """
        Estimate token count for LLM context window planning.

        Uses rough approximation: 1 token ≈ 4 characters

        Args:
            email_data: Email dictionary

        Returns:
            Estimated token count
        """
        char_count = 0

        # Count subject, from, to
        char_count += len(email_data.get('subject', ''))
        char_count += len(email_data.get('from', ''))
        char_count += len(email_data.get('to', ''))

        # Count body (prefer text, fallback to HTML)
        body = email_data.get('body', {})
        if body.get('text'):
            char_count += len(body['text'])
        elif body.get('html'):
            # HTML typically has more markup, so discount it
            char_count += len(body['html']) * 0.6

        # Add overhead for JSON structure
        char_count += len(json.dumps(email_data.get('headers', {}))) * 0.5

        # Rough approximation: 1 token ≈ 4 characters
        return int(char_count / 4)

    def download_message_llm_optimized(self, message_id: str,
                                      download_attachments: bool = True,
                                      embed_images: bool = True,
                                      extract_links: bool = True,
                                      clean_html: bool = True) -> Optional[str]:
        """
        Download message with LLM-optimized enhancements.

        This method adds features specifically for LLM context ingestion:
        - Base64-encoded inline images for vision models
        - Extracted and structured link list
        - Cleaned HTML (removes tracking pixels, excessive styles)
        - Token count estimation

        Args:
            message_id: Gmail message ID
            download_attachments: Whether to download attachments
            embed_images: Embed inline images as Base64 data URIs
            extract_links: Extract and structure URLs
            clean_html: Clean HTML of tracking pixels and noise

        Returns:
            Path to saved JSON file, or None on error
        """
        message = self.get_message(message_id, format='full')
        if not message:
            return None

        try:
            headers = message['payload']['headers']

            # Parse message data (base)
            email_data = {
                'id': message['id'],
                'threadId': message['threadId'],
                'labelIds': message.get('labelIds', []),
                'snippet': message.get('snippet', ''),
                'internalDate': message.get('internalDate', ''),
                'date': self._get_header(headers, 'Date'),
                'subject': self._get_header(headers, 'Subject'),
                'from': self._get_header(headers, 'From'),
                'to': self._get_header(headers, 'To'),
                'cc': self._get_header(headers, 'Cc'),
                'headers': {h['name']: h['value'] for h in headers},
                'body': self._parse_message_body(message['payload']),
                'attachments': [],
                'size': message.get('sizeEstimate', 0),
                'downloaded_at': datetime.now().isoformat()
            }

            # Handle attachments
            attachments = self._get_attachments(message_id, message['payload'])
            if attachments and download_attachments:
                email_att_dir = self.attachments_dir / message_id
                email_att_dir.mkdir(exist_ok=True)

                for att in attachments:
                    print(f"  Downloading attachment: {att['filename']}")
                    filepath = self._download_attachment(
                        message_id,
                        att['attachmentId'],
                        att['filename'],
                        email_att_dir
                    )
                    att['path'] = filepath
                    email_data['attachments'].append(att)

            # === LLM OPTIMIZATIONS ===

            # 1. Extract and structure links
            if extract_links:
                links = self._extract_links(
                    email_data['body'].get('text', ''),
                    email_data['body'].get('html', '')
                )
                email_data['extracted_links'] = links

            # 2. Clean HTML
            if clean_html and email_data['body'].get('html'):
                original_size = len(email_data['body']['html'])
                email_data['body']['html'] = self._clean_html(email_data['body']['html'])
                cleaned_size = len(email_data['body']['html'])
                email_data['html_cleaned'] = True
                email_data['html_size_reduction'] = f"{original_size} -> {cleaned_size} chars ({int(100*(1-cleaned_size/original_size))}% reduction)"

            # 3. Embed inline images for vision models
            if embed_images and email_data['attachments']:
                modified_html, inline_images = self._embed_inline_images(
                    message_id,
                    email_data['body'].get('html', ''),
                    email_data['attachments']
                )
                if inline_images:
                    email_data['body']['html'] = modified_html
                    email_data['inline_images'] = inline_images
                    print(f"  Embedded {len(inline_images)} inline images")

            # 4. Estimate token count
            email_data['estimated_tokens'] = self._estimate_tokens(email_data)

            # 5. Add LLM optimization metadata
            email_data['llm_optimized'] = {
                'version': '1.0',
                'features': {
                    'links_extracted': extract_links,
                    'html_cleaned': clean_html,
                    'images_embedded': embed_images and len(email_data.get('inline_images', [])) > 0
                }
            }

            # Save email JSON
            json_path = self.emails_dir / f"msg_{message_id}.json"
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(email_data, f, indent=2, ensure_ascii=False)

            return str(json_path)

        except Exception as error:
            print(f"Error processing message {message_id}: {error}")
            return None

    def download_thread(self, thread_id: str,
                       download_attachments: bool = True,
                       llm_optimized: bool = False) -> List[str]:
        """
        Download all messages in a conversation thread.

        This is critical for LLM context as it preserves conversation flow
        and chronological ordering.

        Args:
            thread_id: Gmail thread ID
            download_attachments: Whether to download attachments
            llm_optimized: Use LLM-optimized download method

        Returns:
            List of paths to saved JSON files, ordered chronologically
        """
        if not self.service:
            raise Exception("Not authenticated. Call authenticate() first.")

        try:
            # Get thread with all messages
            thread = self.service.users().threads().get(
                userId='me',
                id=thread_id,
                format='full'
            ).execute()

            messages = thread.get('messages', [])
            if not messages:
                print(f"No messages found in thread {thread_id}")
                return []

            print(f"Found {len(messages)} messages in thread {thread_id}")

            # Sort messages by internalDate (chronological order)
            sorted_messages = sorted(
                messages,
                key=lambda m: int(m.get('internalDate', 0))
            )

            # Download each message
            saved_files = []
            for i, msg in enumerate(sorted_messages, 1):
                msg_id = msg['id']
                print(f"[{i}/{len(sorted_messages)}] Downloading message {msg_id}...")

                if llm_optimized:
                    filepath = self.download_message_llm_optimized(msg_id, download_attachments)
                else:
                    filepath = self.download_message(msg_id, download_attachments)

                if filepath:
                    saved_files.append(filepath)

                    # Add thread context to JSON
                    with open(filepath, 'r', encoding='utf-8') as f:
                        email_data = json.load(f)

                    email_data['thread_context'] = {
                        'thread_id': thread_id,
                        'position': i,
                        'total_messages': len(sorted_messages),
                        'message_ids': [m['id'] for m in sorted_messages]
                    }

                    with open(filepath, 'w', encoding='utf-8') as f:
                        json.dump(email_data, f, indent=2, ensure_ascii=False)

            print(f"\n✓ Downloaded {len(saved_files)} messages from thread")
            return saved_files

        except HttpError as error:
            print(f"An error occurred fetching thread {thread_id}: {error}")
            return []
