# My Nas desktop Go helper

The Windows app bundles this helper inside its installer/EXE and starts it as a
hidden child process. It has no installer, service, VPN adapter, or OS route
management. The child uses its own `tsnet` state directory and Go SMB client.

## stdio protocol

Send one UTF-8 JSON object per line to stdin:

```json
{"id":1,"method":"state","params":{}}
```

The response is one JSON object per line. Responses may arrive out of order;
match by `id`. Maximum request line is 1 MiB, with at most eight calls in
flight. Errors use `{"id":1,"error":"..."}`. The child writes no diagnostics
to stdout. The caller must never log request payloads because some contain SMB
passwords or router session bodies.

Parameters are JSON objects and all strings default to empty, booleans to
false. Methods:

| Method | Parameters | Result |
| --- | --- | --- |
| `start` | `state_dir` required; optional `hostname` | null |
| `state` | none | `{state, ips?, error?}` |
| `login` | none | `{url}` (empty URL means already logged in) |
| `logout` | none | null; logs out and closes this app's node |
| `stop` | none | null; closes node and preserves local auth state |
| `discover` | none | `{devices:[{name,ip,os,online}]}` |
| `connect` | `host,user,password,domain,remote` | `{shares,route}` |
| `mount` | `share` | directory listing object |
| `list` | `path` | `{entries,share,host,route,total?,available?}` |
| `media_info` | `path` | `{name,directory,size,modified}` |
| `mkdir` | `path` | null |
| `rename` | `from,to` | null |
| `remove` | `path` | null; one file or empty directory, never recursive |
| `download` | `remote_path,to` (local destination) | null |
| `upload` | `source` (local path), `remote_path` | null |
| `media` | `remote_path` | `{url}` loopback URL, valid while child and SMB session live |
| `stop_media` | none | null; revokes playback URLs, keeps SMB connected |
| `transfer` | none | `{done,total,active,speed}` |
| `cancel` | none | null; interrupts active transfer/connection |
| `batch_begin` | none | `{id}` |
| `batch_end` | `id` | null |
| `disconnect` | none | null |
| `router_request` | `host,body,remote` | router JSON value, or `{body}` if non-JSON |

Results returned as JSON strings by the shared `nasnet` package are decoded
before returning. SMB credentials are accepted only in the stdin request and
are not persisted by the Go bridge. The helper's stdout is protocol-only.

## Build

From `software/android/native`, use the pinned Go toolchain in `go.mod` and
build for the Windows target:

```powershell
$env:GOOS = 'windows'
$env:GOARCH = 'amd64'
go build -trimpath -ldflags='-s -w' -o <private-build-output> ./cmd/mynas-desktop
```

The `nasnet` package shares the Android app's pinned Tailscale and patched SMB
implementation. Keep `software/android/native/assets/native-licenses.txt`
updated or provide the relevant upstream license notices in the Windows
distribution.
