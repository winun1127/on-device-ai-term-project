# Upstream

`agent/`, `ChatApp/`, `LICENSE`, `README.md`, `.gitignore` are copied (not a submodule) from
https://github.com/android/appfunctions at commit `8340c0c93197aa9ddd76dd773fef2ebc0b22c88f`
(2026-11-25, "Hide specialized Gemini models in the model picker and fix the default (#103)").

Local changes on top of upstream (agent only; ChatApp is unchanged):

- LiteRT-LM provider: `agent/app/src/main/java/com/example/appfunctions/agent/data/litertlm/`
  (`LiteRtLmProvider`, `LiteRtLmModelRunner`, `Qwen3PromptFormat`, `PromptContract`), registered in
  `LlmProviderName`, `LlmProviderFactoryImpl`, `di/DataModule.kt`; API key checks pass for it.
- `litertlm-android` 0.20.0 in `agent/gradle/libs.versions.toml`.
- `agent/app/build.gradle.kts`: repo-root `contract/` added as a Java resource dir (prompt contract golden file).
- OpenCL `<uses-native-library>` entries in `agent/app/src/main/AndroidManifest.xml` (GPU backend).
- `AgentDemoViewModelTest`: stubs the new provider so the Gemini model assertions stay as they were.

`scripts/device_run.sh` installs both apps, pushes a model and launches the agent.

`DemoApp/` (Mobile Actions functions, ticket 11) and `scripts/verify_demo_app.sh` are ours, not from upstream.
