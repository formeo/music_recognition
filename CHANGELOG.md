# Changelog

## 1.5.0 — 2026-12-28

### Added
- Local stdio MCP server with tools to read tags, recognize a file, preview processing and apply confirmed changes. Access is limited to `MUSIC_RECOGNITION_ROOT`; conversion and source deletion are not exposed.

## 1.4.0 — 2026-12-07

### Changed
- Require ShazamIO 0.9.x and use its current recognition endpoints and 12-second fingerprint window.
- ShazamIO provides exponential retries for HTTP 429 and 5xx. The outer loop no longer retries 429, so those attempts are not multiplied; `retry_attempts` still applies to other failures.
- Recognition failures now retain their original error; a persistent 429 is reported as `Shazam rate limit (429)` instead of `Could not recognize`.
- `MusicRecognizer` is an async context manager and has `close()`. The CLI and `recognize_and_tag()` close ShazamIO's HTTP client automatically.
- Recognition no longer requires FFmpeg; it is still required for `--convert`.

## 1.3.0

### Added
- Tags are written and read for FLAC, M4A, OGG and Opus, not only MP3. Already tagged files in these formats
  are skipped on the next run instead of being sent to Shazam again.

### Fixed
- `--concurrent` / `max_concurrent` had no effect: files were processed one by one. Files now run concurrently,
  with at most `--concurrent` Shazam requests in flight (default 5). Lower it if Shazam starts rejecting requests.

### Documentation
- README rewritten: processing pipeline, full CLI reference, format support matrix, safety notes and known limitations.

## 1.2.2

### Changed (behavior)
- `--convert` is now **off by default**. Conversion keeps the source file; pass `--delete-source` to remove it.
  Previously every non-MP3 file was transcoded to MP3 and the original (including lossless FLAC/WAV) was deleted.
- `MusicRecognizer.process_directory(convert_formats=...)` now defaults to `False`; new `delete_source` argument.
- Missing album is left empty instead of `"Unknown Album"` (no such tag, no such folder with `--organize`).

### Fixed
- Recognized files were renamed to `name (1).mp3` on every run, even without `--rename`.
- `--rename` replaced the real extension with `.mp3` (a FLAC file became `Artist - Title.mp3`).
- Genre tag contained "Open in Apple Music" instead of the actual genre.
- Cache hits crashed with `TypeError`, which broke the `--dry-run` → real run workflow.
- Tag writing for non-MP3 files now logs a clear "not supported" warning instead of an error.
- Package failed to import on Python 3.13+ (`audioop` removed); `audioop-lts` is now a dependency there.
- Single source of truth for the version (`pyproject.toml`).

### Removed
- `api.py`: imported a module that no longer exists.
