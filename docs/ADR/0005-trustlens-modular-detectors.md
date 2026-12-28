# ADR-0005: TrustLens Modular Open-Source Detector Strategy

- **Status:** Accepted
- **Context:** EasingAI TrustLens must analyze text, URLs, images, audio, and video under a `$0` default spend ceiling, fast CI runtime, and CPU-only developer/demo environments, while still allowing stronger open-source or GPU-accelerated ML detectors later.
- **Options considered:**
  1. Single monolithic ML bundle installed by default (PyTorch, OpenCV, Whisper, Transformers).
  2. Paid third-party detection APIs as the primary backend.
  3. Pure-Python CPU baseline by default plus modular `ModalityDetector` adapters gated behind optional `pyproject.toml` extras and feature flags.
- **Decision:** Adopt option 3. Define a uniform `ModalityDetector` contract managed by `DetectorRegistry` (`src/trustlens/registry.py`). Core dependencies remain pure Python (`fastapi`, `pydantic`, `httpx`). Heavy ML/media libraries live under optional extras (`trustlens-vision`, `trustlens-audio`, `trustlens-video`, `trustlens-ml`). Every detector reports explicit status (`available`, `unavailable`, `degraded`, `disabled`) via `GET /v1/trustlens/detectors`.
- **Trade-offs:** CPU baseline heuristics have lower recall on sophisticated synthetic media than large neural models; however, CI stays fast and free, startup never crashes on missing optional libraries, and stronger adapters can be plugged in without changing API contracts or UI code.
