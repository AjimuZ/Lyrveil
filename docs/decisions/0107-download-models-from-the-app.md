# ADR 0107: The app downloads a model through a container of its own

Status: accepted (2026-12-24). Amends [ADR 0006](0006-docker-socket-confined-to-orchestrator.md) (the containers of the
gate), [ADR 0017](0017-local-only-security-model.md) (what the app can cause outside this computer),
[ADR 0024](0024-selectable-model-profiles.md) (the app only showed the command) and
[ADR 0029](0029-windows-operation-with-docker-volumes.md) (the only service with a route out). Owner request of
2026-12-24: everything, the models included, is done from the app.

## Context
- A missing model stops a reply, a picture or a voice message, and the app could only show a command for PowerShell.
- The services that hold the chats see internal networks only ([ADR 0003](0003-service-topology-and-networks.md)). That
  is what keeps the chats on this computer, and it must not change.
- The tool that downloads exists: `lyrveil.tools.models`, standard library only, HTTPS only, addresses, sizes and hashes
  from the catalog inside its image, `.part` files that a later run resumes.
- A model has 3 to 13 GB. A download lasts minutes or hours, and it meets a restart, a lost connection or a full disk.

## Decision
- **The app keeps no route to the Internet.** A new service, `lyrveil-downloader`, runs the same tool with the command
  `requested`. It joins `lyrveil-download` alone and mounts the models volume and one folder of the data volume,
  `downloads/`, read-only. It gets no `.env`, database, socket, port or GPU.
- **The orchestrator starts and stops it.** It is the third name of the gate, with the same five calls and the same
  checks of name and labels. It is no runtime: it takes no lease, the state machine does not know it, and it never stops
  or delays a reply or a picture. Setup creates its container, and nothing but the orchestrator starts it.
- **The request holds identifiers only.** The backend writes `downloads/request.json`: a new identifier for each start,
  an action and up to 16 profiles of the catalog. The tool reads nothing else from it, takes every address, path, size
  and hash from the catalog of its image, and stops at an unknown profile. The actions are `download` and `discard`.
- **The progress is a file.** The tool replaces `.download.json` in the models volume at most once a second: the
  identifier of the request, the state, the bytes of each profile and a code when it fails. The backend mounts that
  volume read-only and reads it with a size limit and strict types, because a container with a route out wrote it.
- **One lock for both ways.** The tool holds `flock` on `.lock` in the models volume while it downloads, checks or
  deletes. `scripts\lyrveil.cmd models` and the app therefore never work at the same time. The kernel ends the lock with
  the process, so a crash leaves nothing to clean.
- **One download at a time, and it is never restarted alone.** The request file is the record of the open download.
  Pause stops the container and keeps the request, and **Riprendi** writes a new one and starts it. After a restart of
  the computer the request is there and the container does not run: the app says that the download was interrupted.
- **Cancel leaves nothing behind.** It asks the tool for `discard`, which deletes the `.part` files, and the finished
  files of a profile that is still incomplete. A profile that is whole stays.
- **A failure keeps what arrived.** The tool used to delete the `.part` file after its retries, and when the site or the
  network refused. It now keeps it: a hotel network with a page of its own must not cost gigabytes that were right. Only
  a wrong size or hash and a full disk still delete it.
- **The user accepts each license first.** The app refuses a download without it and records the profile, the license,
  its link and the day in `application_settings`.

## Alternatives
- A route out for the backend: the service that holds every chat would get one. This is what the design excludes.
- The Docker socket or `docker compose run` for the backend, or a create call in the gate: one of them turns a mistake
  in the app into control of Docker.
- A proxy that lets one host through: one more service, and the backend would still open the connection.
- A control route that carries the profiles. The gate can start a container but not give it arguments, and a volume that
  both sides see also survives a restart.
- A lock file with an owner inside: a crash leaves it, and then somebody has to decide that it is old.
- A job of the queue: the queue runs one job at a time, so a reply would wait for the download.

## Consequences
- What a compromised backend gains: it can make the container fetch models of the catalog, fill the disk with them, and
  delete unfinished files. It cannot name an address, read an answer or send a byte of a chat.
- What a compromised download container gains: the models volume, the names in the request, and the Internet. It could
  replace a weight file. This was already true of `lyrveil-models`; now it can be started from the app, also from a
  paired phone, as the other settings ([ADR 0053](0053-lan-access-with-a-pairing-key.md)).
- `downloads/` holds the names of models and no private data. Backups do not contain it.
- An installation from before this record has no such container. `start.cmd` finds it missing and runs setup, which also
  creates the folder. Until then the app answers `DOWNLOADER_MISSING` and names `setup.cmd`.
- Free space is that of Docker's disk, which can be larger than what the Windows drive has left. `setup.cmd` and
  `start.cmd` check the drive.
- The catalog of the backend and the one of the tool are the same file of the same image, but a container that was not
  recreated after a rebuild keeps the old image. It then refuses the new profile, and setup recreates it.
- Tests: the tool, the gate, the control API, the backend and the containers. They passed on 2026-12-25, but the
  `docker` part, with the real containers, has not run.
