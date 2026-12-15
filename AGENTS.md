# AI Lektor

- Keep the interface, errors, setup instructions and decision notes in Polish. Write code, identifiers, comments and file names in English.
- Preserve the local single-worker FastAPI app, durable JSON jobs, React/Vite strict TypeScript and small CSS components. Keep paths portable with pathlib. Do not commit .env, keys, jobs, environments, caches or model weights.
- Treat uploads as untrusted. Keep the 200 MB limit, validate suffix and MIME, generate file names, allowlist downloads and voices. Never log provider secrets.
- Add providers behind Translator or TTSEngine. Load expensive models lazily and cache them. Keep CPU int8 and CUDA float16 paths. Preserve offline inference after model download.
- Preserve original segment IDs and times. After a translation edit invalidate stale voice audio. Recompute the timeline after regeneration. Keep API manifest and MP3 playback aligned.
- YouTube is embed-only, via the official IFrame Player API. Never fetch or extract video or audio. Start Web Audio only on a user gesture and release timers, sources and context on teardown.
- Start from the root with `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\dev.ps1` or `bash scripts/dev.sh`. Avoid running multiple servers on the same job directory.
- Before a stage commit, run backend tests and Ruff from the root, frontend Vitest, ESLint, Prettier and build from frontend. See README for exact commands. Keep model tests under the integration marker, use a temporary data directory for job tests. Check changed workflows in a browser and record design choices in docs/DECISIONS.md.
