"""Drive access, read only: signing in, listing folders, downloading files, comments on a document."""
from __future__ import annotations

import os
from http.client import HTTPException
from pathlib import Path

from google.oauth2 import service_account
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from httplib2 import Http

import config
import local_copies

BASE_DIR = Path(__file__).resolve().parent


def _default_key_file() -> str:
    # First JSON file in the local Credentials folder that is no Google sign-in of shares.py (the folder is excluded via .gitignore)
    found = [p for p in sorted((BASE_DIR / "Credentials").glob("*.json")) if not p.name.startswith("oauth_")]
    return str(found[0]) if found else str(BASE_DIR / "Credentials/service-account.json")


KEY_FILE = Path(config.get("AVMAPPER_KEY_FILE", "PODCAST_HELPER_KEY_FILE", default=_default_key_file()))
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]  # avmapper never changes anything in Drive
RETRIES = 3  # Drive hiccups (timeout, 5xx, rate limit, network): the client retries with backoff


class Connection(Http):
    """The client retries lost connections, but not one that ends in the middle of an answer (IncompleteRead)."""

    def request(self, *args, **kwargs):
        try:
            return super().request(*args, **kwargs)
        except HTTPException as exc:
            self.connections.clear()  # the broken one must not be used again
            raise ConnectionResetError(repr(exc)) from exc


def get_drive_service():
    if os.environ.get("AVMAPPER_SHARED_FOLDER_ID") and not local_copies.TEMPORARY:  # the avmapper Google account, view only
        import shares
        creds = shares.credentials()
    else:
        creds = service_account.Credentials.from_service_account_file(str(KEY_FILE), scopes=SCOPES)
    return build("drive", "v3", http=AuthorizedHttp(creds, http=Connection(timeout=30)))  # a stalled connection is tried again soon


def list_files(service, folder_id: str) -> list[dict]:
    if not folder_id:
        return []
    files: list[dict] = []
    page_token = None
    while True:
        resp = (
            service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed = false",
                pageSize=100, supportsAllDrives=True, includeItemsFromAllDrives=True,
                pageToken=page_token,
                fields="nextPageToken, files(id, name, size, mimeType, createdTime, modifiedTime, webViewLink, owners(emailAddress, displayName))",
            )
            .execute(num_retries=RETRIES)
        )
        files.extend(resp.get("files", []) or [])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return files


def walk(service, folder_id: str) -> list[dict]:
    """All files in the folder tree, each with its folder path ("Scripts/Episode 3/") under "folder"."""
    roots = [r for r in folder_id.split(",") if r]  # several folders one person shared form one project
    files, folders = [], [(r, "") for r in roots]
    if len(roots) > 1:  # keep each folder's name, it is context ("Skripte Person A")
        folders = [(r, service.files().get(fileId=r, fields="name", supportsAllDrives=True).execute(num_retries=RETRIES).get("name", "") + "/") for r in roots]
    while folders:  # whole tree: plans often sit in subfolders; the folder path is context ("scripts for ...")
        folder_id, path = folders.pop()
        for f in list_files(service, folder_id):
            if f.get("mimeType") == "application/vnd.google-apps.folder":
                folders.append((f["id"], f"{path}{f.get('name', '')}/"))
            else:
                files.append(dict(f, folder=path, parent_id=folder_id))  # not "path": that key means a local file
    return files


def download_file(service, file_id: str, dest_path: Path) -> Path:
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    request = service.files().get_media(fileId=file_id, supportsAllDrives=True)
    part = dest_path.with_name(".part")  # the real name appears only once the file is complete
    with part.open("wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk(num_retries=RETRIES)
    part.replace(dest_path)
    return dest_path


def fetch_doc_comments(service, file_id: str) -> list[dict]:
    if not file_id:
        return []
    all_comments: list[dict] = []
    page_token = None
    while True:
        resp = (
            service.comments()
            .list(
                fileId=file_id,
                pageSize=100,
                pageToken=page_token,
                includeDeleted=False,
                fields="nextPageToken,comments(id,content,author(displayName),createdTime,resolved,quotedFileContent(value))",
            )
            .execute(num_retries=RETRIES)
        )
        all_comments.extend(resp.get("comments", []) or [])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return all_comments
