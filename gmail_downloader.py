#!/usr/bin/env python3
"""
Gmail Downloader CLI

Command-line interface for downloading and managing Gmail messages.
"""

import argparse
import sys
from gmail_client import GmailClient


def cmd_auth(args):
    """Authenticate with Gmail API."""
    print("Authenticating with Gmail...")
    client = GmailClient(
        credentials_path=args.credentials,
        token_path=args.token,
        download_dir=args.output
    )
    client.authenticate()
    print("\nAuthentication successful!")
    print(f"Token saved to: {args.token}")


def cmd_list(args):
    """List emails matching criteria."""
    client = GmailClient(
        credentials_path=args.credentials,
        token_path=args.token,
        download_dir=args.output
    )
    client.authenticate()

    print(f"\nListing messages (max: {args.max})...")
    if args.query:
        print(f"Query: {args.query}")

    messages = client.list_messages(
        query=args.query,
        max_results=args.max,
        label_ids=args.labels.split(',') if args.labels else None
    )

    if not messages:
        print("No messages found.")
        return

    print(f"\nFound {len(messages)} message(s):\n")
    for i, msg in enumerate(messages, 1):
        print(f"{i}. ID: {msg['id']}, Thread: {msg['threadId']}")

    print(f"\nTo download these messages, use:")
    print(f"  python gmail_downloader.py download --ids {' '.join([m['id'] for m in messages[:5]])}")


def cmd_download(args):
    """Download specific emails by ID."""
    client = GmailClient(
        credentials_path=args.credentials,
        token_path=args.token,
        download_dir=args.output
    )
    client.authenticate()

    message_ids = args.ids
    print(f"\nDownloading {len(message_ids)} message(s)...\n")

    saved_files = client.batch_download(
        message_ids,
        download_attachments=not args.no_attachments,
        show_progress=True
    )

    print(f"\n✓ Successfully downloaded {len(saved_files)} message(s)")
    print(f"✓ Saved to: {client.emails_dir}")
    if not args.no_attachments:
        print(f"✓ Attachments saved to: {client.attachments_dir}")


def cmd_search(args):
    """Search for emails and optionally download them."""
    client = GmailClient(
        credentials_path=args.credentials,
        token_path=args.token,
        download_dir=args.output
    )
    client.authenticate()

    print(f"\nSearching for: {args.query}")
    print(f"Max results: {args.max}\n")

    messages = client.search_messages(
        query=args.query,
        max_results=args.max
    )

    if not messages:
        print("No messages found matching your query.")
        return

    print(f"Found {len(messages)} message(s)")

    if args.download:
        print("\nDownloading messages...\n")
        message_ids = [msg['id'] for msg in messages]
        saved_files = client.batch_download(
            message_ids,
            download_attachments=not args.no_attachments,
            show_progress=True
        )
        print(f"\n✓ Successfully downloaded {len(saved_files)} message(s)")
        print(f"✓ Saved to: {client.emails_dir}")
    else:
        print("\nMessage IDs:")
        for i, msg in enumerate(messages, 1):
            print(f"{i}. {msg['id']}")
        print(f"\nTo download these, add --download flag")


def cmd_download_all(args):
    """Download all emails (with confirmation)."""
    client = GmailClient(
        credentials_path=args.credentials,
        token_path=args.token,
        download_dir=args.output
    )
    client.authenticate()

    # Get count first
    print("\nCounting messages...")
    messages = client.list_messages(
        query=args.query if args.query else '',
        max_results=args.max
    )

    if not messages:
        print("No messages found.")
        return

    print(f"\nFound {len(messages)} message(s) to download.")

    if not args.yes:
        response = input(f"\nThis will download {len(messages)} emails. Continue? [y/N]: ")
        if response.lower() not in ['y', 'yes']:
            print("Cancelled.")
            return

    print("\nDownloading...\n")
    message_ids = [msg['id'] for msg in messages]
    saved_files = client.batch_download(
        message_ids,
        download_attachments=not args.no_attachments,
        show_progress=True
    )

    print(f"\n✓ Successfully downloaded {len(saved_files)} message(s)")
    print(f"✓ Saved to: {client.emails_dir}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description='Gmail Downloader - Download and manage your Gmail messages',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Authenticate
  python gmail_downloader.py auth

  # List recent emails
  python gmail_downloader.py list --max 10

  # Search for emails
  python gmail_downloader.py search "from:example@gmail.com" --max 20

  # Search and download
  python gmail_downloader.py search "has:attachment after:2024/10/01" --download

  # Download specific emails by ID
  python gmail_downloader.py download --ids 18c5f2a3b4d1e9f0 18c5f2a3b4d1e9f1

  # Download all emails from inbox (with confirmation)
  python gmail_downloader.py download-all --max 1000

  # Download emails without attachments
  python gmail_downloader.py search "subject:invoice" --download --no-attachments

Query syntax examples:
  from:user@example.com          Emails from specific sender
  to:user@example.com            Emails to specific recipient
  subject:meeting                Emails with 'meeting' in subject
  has:attachment                 Emails with attachments
  is:unread                      Unread emails
  is:starred                     Starred emails
  after:2024/10/01               Emails after date
  before:2024/10/31              Emails before date
  larger:5M                      Emails larger than 5MB
  in:inbox                       Emails in inbox
  label:important                Emails with specific label
        """
    )

    # Global arguments
    parser.add_argument(
        '--credentials',
        default='credentials.json',
        help='Path to credentials.json (default: credentials.json)'
    )
    parser.add_argument(
        '--token',
        default='token.json',
        help='Path to token.json (default: token.json)'
    )
    parser.add_argument(
        '--output',
        default='downloads',
        help='Output directory for downloads (default: downloads)'
    )

    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Auth command
    parser_auth = subparsers.add_parser('auth', help='Authenticate with Gmail API')
    parser_auth.set_defaults(func=cmd_auth)

    # List command
    parser_list = subparsers.add_parser('list', help='List emails')
    parser_list.add_argument('--query', default='', help='Gmail search query')
    parser_list.add_argument('--max', type=int, default=10, help='Max results (default: 10)')
    parser_list.add_argument('--labels', help='Comma-separated label IDs (e.g., INBOX,UNREAD)')
    parser_list.set_defaults(func=cmd_list)

    # Download command
    parser_download = subparsers.add_parser('download', help='Download specific emails by ID')
    parser_download.add_argument('--ids', nargs='+', required=True, help='Message IDs to download')
    parser_download.add_argument('--no-attachments', action='store_true',
                                help='Skip downloading attachments')
    parser_download.set_defaults(func=cmd_download)

    # Search command
    parser_search = subparsers.add_parser('search', help='Search for emails')
    parser_search.add_argument('query', help='Gmail search query')
    parser_search.add_argument('--max', type=int, default=20, help='Max results (default: 20)')
    parser_search.add_argument('--download', action='store_true',
                              help='Download found messages')
    parser_search.add_argument('--no-attachments', action='store_true',
                              help='Skip downloading attachments')
    parser_search.set_defaults(func=cmd_search)

    # Download all command
    parser_download_all = subparsers.add_parser('download-all',
                                               help='Download all emails (use with caution)')
    parser_download_all.add_argument('--max', type=int, default=500,
                                    help='Max emails to download (default: 500)')
    parser_download_all.add_argument('--query', default='',
                                    help='Optional query to filter emails')
    parser_download_all.add_argument('--no-attachments', action='store_true',
                                    help='Skip downloading attachments')
    parser_download_all.add_argument('-y', '--yes', action='store_true',
                                    help='Skip confirmation prompt')
    parser_download_all.set_defaults(func=cmd_download_all)

    # Parse arguments
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    # Execute command
    try:
        args.func(args)
    except KeyboardInterrupt:
        print("\n\nCancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
