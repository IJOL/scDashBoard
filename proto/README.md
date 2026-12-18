# Telemetry schemas

`sc/game/telemetry/v1/api.proto` and `types.proto` are copies of the official
schemas from the Star Citizen SDK (https://github.com/cig-oss/starcitizen-sdk),
`crates/sc-telemetry-proto/proto/`, matching Star Citizen Alpha 5.0.0 (SDK
release, December 2026).

Each SDK release matches one game version; the schemas can change between
game patches (see the SDK's SCHEMAS.md). To update after a game patch, copy
the two files from the SDK release matching your game version, then
regenerate the stubs from the project root:

```powershell
.venv\Scripts\python.exe -m pip install grpcio-tools   # once, if missing
.venv\Scripts\python.exe -m grpc_tools.protoc -I proto --python_out=src --grpc_python_out=src proto/sc/game/telemetry/v1/types.proto proto/sc/game/telemetry/v1/api.proto
```

The generated files under `src/sc/` are committed so the app runs without
protoc. They are Python namespace packages (no `__init__.py` needed).

License: the schemas come from the Star Citizen SDK, source-available under
the Star Citizen Developer Terms and Licence (free use for non-commercial
Star Citizen projects). The project's own code carries no third-party code.