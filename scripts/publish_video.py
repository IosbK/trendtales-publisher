#!/usr/bin/env python3
"""Publish one existing TrendTales video to YouTube and Instagram Reels."""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlparse
import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

YOUTUBE_SCOPE = ["https://www.googleapis.com/auth/youtube.upload"]
GRAPH_BASE = "https://graph.facebook.com"

def probe(path: Path) -> dict:
    result = subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)

def validate_video(path: Path) -> dict:
    if not path.is_file(): raise RuntimeError(f"Video file does not exist: {path}")
    info = probe(path); streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video or not audio: raise RuntimeError("Video and audio streams are both required.")
    width, height = int(video.get("width", 0)), int(video.get("height", 0))
    duration = float(info.get("format", {}).get("duration", 0))
    if width < 720 or height < 1280: raise RuntimeError(f"Resolution below 720x1280: {width}x{height}")
    if height == 0 or abs(width / height - 9 / 16) > 0.012: raise RuntimeError(f"Expected vertical 9:16 video; got {width}x{height}")
    if not 10 <= duration <= 60: raise RuntimeError(f"Expected 10–60 seconds; got {duration:.2f}s")
    if video.get("codec_name") != "h264": raise RuntimeError(f"Expected H.264 video; got {video.get('codec_name')}")
    if audio.get("codec_name") not in {"aac", "mp3", "opus"}: raise RuntimeError(f"Unsupported audio codec: {audio.get('codec_name')}")
    return {"width":width,"height":height,"duration":duration,"video_codec":video.get("codec_name"),"audio_codec":audio.get("codec_name")}

def download_public_video(url: str, destination: Path) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc: raise RuntimeError("Instagram video URL must be a valid HTTPS public URL.")
    with requests.get(url, stream=True, timeout=(30,180)) as response:
        response.raise_for_status()
        if "text/html" in response.headers.get("content-type","").lower(): raise RuntimeError("Instagram video URL returned HTML, not a video file.")
        total = 0
        with destination.open("wb") as output:
            for chunk in response.iter_content(chunk_size=1024*1024):
                if not chunk: continue
                total += len(chunk)
                if total > 300*1024*1024: raise RuntimeError("Video exceeds configured 300 MB Reel limit.")
                output.write(chunk)
    if total == 0: raise RuntimeError("Downloaded video is empty.")

def youtube_credentials() -> Credentials:
    raw = os.environ.get("GOOGLE_OAUTH_TOKEN_JSON","")
    if not raw: raise RuntimeError("Missing repository secret GOOGLE_OAUTH_TOKEN_JSON.")
    creds = Credentials.from_authorized_user_info(json.loads(raw), scopes=YOUTUBE_SCOPE)
    if not creds.refresh_token: raise RuntimeError("Google OAuth refresh_token is missing.")
    if creds.expired or not creds.valid: creds.refresh(Request())
    return creds

def prepare_instagram_reel(video_url: str, caption: str) -> tuple[str,str,str]:
    token = os.environ.get("INSTAGRAM_ACCESS_TOKEN",""); user_id = os.environ.get("INSTAGRAM_USER_ID","")
    version = os.environ.get("META_GRAPH_API_VERSION","v27.0")
    if not token or not user_id: raise RuntimeError("Missing INSTAGRAM_ACCESS_TOKEN or INSTAGRAM_USER_ID.")
    base = f"{GRAPH_BASE}/{version}"
    created = requests.post(f"{base}/{user_id}/media", data={"media_type":"REELS","video_url":video_url,"caption":caption,"share_to_feed":"true","access_token":token}, timeout=60)
    created.raise_for_status(); container_id = created.json().get("id")
    if not container_id: raise RuntimeError(f"Instagram returned no container ID: {created.text[:500]}")
    deadline = time.monotonic()+900
    while time.monotonic() < deadline:
        status = requests.get(f"{base}/{container_id}", params={"fields":"status_code,status","access_token":token}, timeout=30)
        status.raise_for_status(); payload = status.json(); code = payload.get("status_code")
        print(f"Instagram container status: {code}")
        if code == "FINISHED": return container_id,token,user_id
        if code in {"ERROR","EXPIRED"}: raise RuntimeError(f"Instagram container failed: {payload}")
        time.sleep(15)
    raise RuntimeError("Timed out waiting for Instagram Reel processing.")

def publish_youtube(video_path: Path, metadata: dict) -> str:
    youtube = build("youtube","v3",credentials=youtube_credentials(),cache_discovery=False)
    request = youtube.videos().insert(part="snippet,status",body={"snippet":{"title":metadata["title"],"description":metadata["description"],"tags":metadata["tags"],"categoryId":metadata.get("category_id","27")},"status":{"privacyStatus":"public","selfDeclaredMadeForKids":False}},media_body=MediaFileUpload(str(video_path),mimetype="video/mp4",resumable=True))
    response = request.execute(); video_id = response["id"]
    print(f"YouTube published: https://www.youtube.com/watch?v={video_id}")
    return video_id

def publish_instagram(container_id: str, token: str, user_id: str) -> str:
    version = os.environ.get("META_GRAPH_API_VERSION","v27.0")
    response = requests.post(f"{GRAPH_BASE}/{version}/{user_id}/media_publish",data={"creation_id":container_id,"access_token":token},timeout=60)
    response.raise_for_status(); media_id = response.json().get("id")
    if not media_id: raise RuntimeError(f"Instagram returned no media ID: {response.text[:500]}")
    print(f"Instagram Reel published. Media ID: {media_id}")
    return media_id

def main() -> int:
    parser=argparse.ArgumentParser()
    parser.add_argument("--video",type=Path,required=True); parser.add_argument("--metadata",type=Path,required=True); parser.add_argument("--public-video-url",required=True)
    args=parser.parse_args()
    if os.environ.get("CONFIRM_PUBLICATION","").lower() != "yes": raise RuntimeError("Publication blocked; workflow input confirm_publication must be yes.")
    metadata=json.loads(args.metadata.read_text(encoding="utf-8"))
    details=validate_video(args.video); print(f"Local media validation passed: {details}")
    youtube_credentials()
    check_file=args.video.with_name("instagram-source-check.mp4")
    try:
        download_public_video(args.public_video_url,check_file)
        remote_details=validate_video(check_file); print(f"Public Instagram URL verified: {remote_details}")
    finally:
        check_file.unlink(missing_ok=True)
    # Prepare Instagram first, but do not publish until YouTube succeeds.
    container_id,token,user_id=prepare_instagram_reel(args.public_video_url,metadata["instagram_caption"])
    yt_id=publish_youtube(args.video,metadata)
    ig_id=publish_instagram(container_id,token,user_id)
    print("BOTH PLATFORMS PUBLISHED")
    print(f"YouTube: https://www.youtube.com/watch?v={yt_id}")
    print(f"Instagram media ID: {ig_id}")
    return 0

if __name__=="__main__":
    try: raise SystemExit(main())
    except Exception as exc:
        print(f"PUBLICATION FAILED: {exc}",file=sys.stderr); raise SystemExit(1)
