"""
Gmail Client Module

Provides OAuth2 authentication and methods for accessing Gmail messages,
downloading emails with attachments, and searching through your mailbox.
"""

import os
import json
import base64
import pickle
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Any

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
