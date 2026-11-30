# Hapa Living Comic Interface Contract

Core API: `GET /health`, `GET /capabilities`, issue/docs reads, and `POST /api/generate`; UI is the SwiftUI macOS viewer/editor. CLI: `PYTHONPATH=backend python3 -m living_comic.cli <idea> [--panels N --style NAME --provider mock|hapa-ltx --tts-provider mock|mac-say|command]`.

Use the mock provider for safe local validation. Hapa LTX generation needs its local token/runtime. Verify with Python unit tests and `swift build` in `swiftui/LivingComicBook`.
