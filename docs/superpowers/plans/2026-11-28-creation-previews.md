# Creation voice and caption previews implementation plan

Goal: let the user approve actual narration before assembly, reuse complete favorite voice recipes, and approve an actual caption preview using PeakCut's existing styles.

Architecture: retain the five documented stages, introduce explicit review stops within stages 3 and 4, bind approvals to file/config hashes and invalidate them on relevant edits. Reuse existing caption ASS templates in the FFmpeg finishing path; previews and exports use the same renderer. Keep 9:16 and reread prompt files and generated documents before every stage operation.

Tech stack: Python/FastAPI, native speech alignment, FFmpeg, Remotion, plain JavaScript.

- [x] Voice configuration helper: validate a JSON recipe, preserve effective settings without credentials, apply provider controls, test request bodies and rejection of unsupported fields.
- [x] Caption rendering: native Bounce/Hype/Clean styles, actual speech word timestamps, cache alignment by audio hash, produce short video and still with identical final styling; test real output.
- [x] Storage and orchestration: per-project voice/style/review preferences, concatenated narration preview, waiting_narration and waiting_captions, hashed approvals, favorite saving from the approved recipe, no auto-advance around review gates.
- [x] API and interface: choices for saved voices and caption styles; JSON voice controls; listen/approve/retry narration and caption preview/approve/change style. Preserve channel isolation and progress/player continuity.
- [x] Verify existing suites before/after backend changes, targeted tests, Node/UI checks, browser review, and a real local caption preview. No publication and no simulated user approval.

Interface contract: new project fields voice_config (safe recipe), caption_style (bounce/hype/clean), review_narration (default true), review_captions (default true). Public narration_preview {audio,sha256,voice_config}; captions_preview {video,image,sha256,style}; preview preference fields remain public without keys. Decisions approve_narration {sha256,save_favorite,name}, retry_narration {voice_config}, preview_captions {style}, approve_captions {sha256}, select_voice {voice_config}. All decisions check ownership and active-operation state.

Independent ownership: voice worker edits studio/ai.py and new studio/creation_voice.py only; caption worker edits studio/creation_timeline.py, studio/creation_remotion.py, new studio/creation_captions.py and relevant my-video files only; UI worker edits web/creation.js and its own preview tests only. Root owns storage, routes, orchestration and integration.

Verification: baseline and final python tests/run.py completed with exit 0; all four UI scripts passed; native caption tests render Bounce/Hype/Clean video+still; node schema8 and lint/TypeScript passed. Existing real narration preview (41.14s) is waiting_narration with no approval.
