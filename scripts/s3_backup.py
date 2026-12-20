"""Uploads, lists and downloads files in the backup bucket with boto3, using the instance role instead of access keys.
Needs BACKUP_BUCKET set; the region comes from AWS_REGION. Run as python3 scripts/s3_backup.py upload|list|download.
"""

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def backup_key(now: datetime, prefix: str = "postgres") -> str:
    return f"{prefix}/{now:%Y/%m}/issuepilot-{now:%Y%m%dT%H%M%SZ}.sql.gz"


def make_client():
    import boto3  # pyright: ignore[reportMissingImports]  # only the server installs boto3 (setup.sh); the tests use a fake client

    return boto3.client("s3", region_name=os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION"))


def bucket_name() -> str:
    name = os.environ.get("BACKUP_BUCKET")
    if not name:
        sys.exit("error: set BACKUP_BUCKET to the bucket name")
    return name


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    upload = commands.add_parser("upload", help="upload a file")
    upload.add_argument("file", type=Path)
    upload.add_argument("--key", help="object key; defaults to a timestamped database backup key")
    listing = commands.add_parser("list", help="list objects under a prefix")
    listing.add_argument("prefix", nargs="?", default="")
    download = commands.add_parser("download", help="download an object")
    download.add_argument("key")
    download.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    client = make_client()
    bucket = bucket_name()

    if args.command == "upload":
        if not args.file.is_file():
            sys.exit(f"error: {args.file} is not a file")
        key = args.key or backup_key(datetime.now(timezone.utc))
        client.upload_file(str(args.file), bucket, key)
        print(f"uploaded s3://{bucket}/{key}")
    elif args.command == "list":
        response = client.list_objects_v2(Bucket=bucket, Prefix=args.prefix)
        for item in response.get("Contents", []):
            print(f"{item['LastModified']:%Y-%m-%d %H:%M}  {item['Size']:>12}  {item['Key']}")
    else:
        client.download_file(bucket, args.key, str(args.destination))
        print(f"downloaded s3://{bucket}/{args.key} to {args.destination}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
