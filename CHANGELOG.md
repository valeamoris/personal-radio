# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0.0] - 2026-05-09

### Added
- Added FeelUOwn "个人电台" GUI plugin flow with morning/vibe entry points, async orchestration, and playlist handoff.
- Added QQ Music provider integration for search and playable media resolution.
- Added FFmpeg pre-mix support to blend DJ TTS intros over low-volume song bed music before normal playback.
- Added persisted playable show storage and resume support, including `latest_show_done.json` load/save path.

### Changed
- Refactored radio runtime to separate show persistence concerns into `ShowStore` and simplify resume/pipeline behavior.
- Added shutdown-time signal cleanup to avoid macOS exit crash from `live_lyric.sentence_changed` aio receiver teardown timing.
- Expanded test coverage for E2E radio flow, QQ Music provider parsing, shutdown safety path, and show persistence roundtrips.

### Fixed
- Fixed provider test runtime failures when FeelUOwn is not installed by introducing explicit test-side FeelUOwn mocks.
