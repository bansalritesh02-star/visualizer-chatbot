# QDC Attach-Mode Session Flow

Describes how QDC attaches to an already-running tool process (e.g. hdloffice)
instead of spawning one, from `CreateSession` through to an `Active` session.

## Participants

- **Client** — caller of the QDC API (e.g. hdlclient, CLI).
- **QdcApiGateway** (`src/qdc/src/qdc_api_gateway.cxx`) — implements `QuestaDebugController.CreateSession`.
- **SessionManager** (`src/qdc/src/session_manager.cxx`) — owns session lifecycle/state.
- **AttachServerManager** (`src/qdc/src/attach_server_manager.cxx`) — `IServerManager` backend for attach-mode sessions.
- **Tool** (e.g. hdloffice) — the already-running process being attached to; hosts `QuestaAttachService` and calls back into `QuestaServerRegistry`.
- **QdcRegistryService** (`src/qdc/src/qdc_registry_service.cxx`) — implements `QuestaServerRegistry.RegisterServer`, QDC's side of the callback.

## Steps

1. **Client calls `CreateSession`** with the `running_tool` oneof set
   (`RunningToolContext.tool_name` + `tool_address`).
   `QdcApiGateway::CreateSession` → `sBuildToolConfig()` validates the fields
   and builds an `internal::ToolConfig` with `dAttachMode = true`.

2. **Session creation dispatch.** `SessionManager::mCreateSession()`:
   - Generates a session id, stores a `SessionEntry` in state `Creating`.
   - Because `dAttachMode` is set, constructs an `AttachServerManager` (not a
     `ServerManager`).
   - Registers a death notifier that wakes `dRegistrationCv`.
   - Attach sessions always "spawn" logically (`lShouldSpawn` is true), so it
     calls `_mAddServerAndSetState()`.

3. **Issuing the attach request.** `_mAddServerAndSetState()` calls
   `xServerMgr->mAddServer(xConfig)`, which for attach mode dispatches to
   `AttachServerManager::mAddServer()`:
   - Opens a gRPC channel to `dToolAddress` (the running tool).
   - Generates a per-attempt `dAttachToken`.
   - Sends `QuestaAttachService.RequestAttach` (host implementation: e.g.
     `questaGrpcQdcAttachService` on the hdloffice side) with
     `qdc_callback_address` (QDC's own registry address), `session_id`, and
     `attach_token`, tagged with the `qdc-session-id` gRPC metadata.
   - On `STATUS_CODE_OK`, returns `grpc::Status::OK` — this only means the
     tool *accepted* the attach request, not that it has registered yet.

   Back in `_mAddServerAndSetState()`, the session moves to
   `SessionState::Pending` with a message such as
   `"Attached to running <tool> at <addr>; waiting for register"`.

4. **Optional blocking wait.** If `wait_for_active` was requested,
   `mCreateSession()` calls `_mWaitForRegistration()`, which blocks on
   `dRegistrationCv` until either the session id appears in
   `dRegisteredSessions` or the attach manager reports the backend died
   (`mHasDied()`), bounded by `spawn_timeout_ms`.

5. **Tool calls back into QDC.** Asynchronously, the attached tool calls
   `QuestaServerRegistry.RegisterServer` on QDC's callback address, carrying
   `qdc-session-id` metadata. This lands in
   `QdcRegistryService::RegisterServer`, which:
   - Validates the `qdc-session-id` metadata is present.
   - Calls `SessionManager::mNotifyServerRegistration(sessionId, server_address)`.

6. **Registration processed.** `mNotifyServerRegistration()` looks up the
   `IServerManager` for the session and calls its `mOnServerRegistered(xServerAddress)`
   — for attach mode this is `AttachServerManager::mOnServerRegistered()`,
   which adopts the registered address as the backend channel if it differs
   from the original attach address.

   Back in `QdcRegistryService::RegisterServer`, on success it calls
   `SessionManager::mOnServerRegistered()` (the session-level one), which:
   - Refreshes/creates the proxy channel in `ResponseHandler` (`dChannelMgr`).
   - Sets `dServicesAvailable`, `dDbLoadingTimeMs`, etc.
   - Transitions the session to `SessionState::Active`.
   - Inserts the session id into `dRegisteredSessions` and notifies
     `dRegistrationCv`, waking any blocked `mCreateSession()` caller from
     step 4.

## Diagram

```mermaid
sequenceDiagram
    participant Client
    participant QdcApiGateway
    participant SessionManager
    participant AttachServerManager
    participant Tool as Tool (e.g. hdloffice)
    participant QdcRegistryService

    Client->>QdcApiGateway: CreateSession(running_tool)
    QdcApiGateway->>SessionManager: mCreateSession()
    SessionManager->>AttachServerManager: mAddServer(config)
    AttachServerManager->>Tool: RequestAttach(callback_addr, session_id, attach_token)
    Tool-->>AttachServerManager: OK (accepted)
    SessionManager-->>Client: session=Pending (or blocks if wait_for_active)
    Tool->>QdcRegistryService: RegisterServer(session_id via metadata)
    QdcRegistryService->>SessionManager: mNotifyServerRegistration()
    SessionManager->>AttachServerManager: mOnServerRegistered(addr)
    QdcRegistryService->>SessionManager: mOnServerRegistered()
    SessionManager->>SessionManager: state=Active, notify dRegistrationCv
```

## Notes / gaps

- `RequestAttachRequest.attach_token` is generated and sent by
  `AttachServerManager`, but `RegisterServerRequest` (the tool's callback) has
  no field to echo it back, and `QdcRegistryService::RegisterServer` does not
  validate it. Full token-bound handshake validation would require a proto
  change to `qdc_registration.proto`.
