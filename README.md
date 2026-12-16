# TrendTales Publisher

A separate, manual, approval-gated publisher for the **existing** TrendTales video. This repository does not generate videos and does not modify `daily-youtube-shorts-automation`.

## Current video

- File expected at: `assets/airplane-window-short.mp4`
- Topic: Why Do Airplane Windows Have a Tiny Hole?
- Technical inspection of the supplied file: MP4, H.264 video, AAC audio, 1080x1920, 30 fps, 35 seconds, about 9.7 MB.
- YouTube title, description, tags, and Instagram caption: `metadata/airplane-window.json`

## One-time setup

1. Add the supplied video to this public repository at `assets/airplane-window-short.mp4`. The repository is public so Instagram can fetch the raw video URL. Do not put credentials in the repository.
2. In **Settings → Secrets and variables → Actions → New repository secret**, add:
   - `GOOGLE_OAUTH_TOKEN_JSON` — copy the same value used by the existing repository. The old repository's secret is not readable or copied automatically.
   - `INSTAGRAM_ACCESS_TOKEN` — a valid Meta/Instagram publishing access token.
   - `INSTAGRAM_USER_ID` — the Instagram Professional account ID for @trendtales.tv.
3. The Instagram account must be a Creator or Business account and the Meta app/token must have the required content-publishing permissions. The video URL must be publicly reachable by Meta.
4. Open **Actions → Publish Existing TrendTales Video → Run workflow**. The default `no` skips the publishing job. Select `yes` only when you intend to publish publicly; selecting yes starts the actual upload and publication.

The workflow is manual only. There is no schedule and no video generation.

## What it does

- Downloads the repository-hosted MP4 from its raw URL for the Instagram container flow.
- Runs the media checks used by the reference repository: vertical 9:16, at least 720x1280, 10–60 seconds, H.264 video and supported audio.
- Prepares and waits for the Instagram Reel container before starting the YouTube upload.
- Uploads to YouTube using the reference repository's `GOOGLE_OAUTH_TOKEN_JSON` secret format and Google authorized-user OAuth refresh flow.
- Publishes the Instagram Reel after the YouTube upload succeeds.
- Prints resulting post IDs/URLs where available.

## Important

- A public YouTube upload and Instagram Reel publication are real public actions. The workflow refuses to publish unless `confirm_publication=yes`.
- YouTube upload and Instagram publishing are separate platform operations. If a platform fails after the other succeeds, the first successful post cannot be rolled back automatically.
- The Instagram publishing API needs a public video URL; a local GitHub Actions file path alone is not sufficient.
- Never commit OAuth tokens, access tokens, app secrets, or personal credentials.
- This repository is independent. The existing `daily-youtube-shorts-automation` repository and its workflows remain unchanged.

## Reference

The YouTube OAuth secret name, authorized-user token parsing, refresh behavior, and resumable upload conventions were taken from `IosbK/daily-youtube-shorts-automation`. No files in that repository were edited.
