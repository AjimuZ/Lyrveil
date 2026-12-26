# Operations

Status: accepted (2026-11-01), revised 2026-11-05 for model profiles, the 32 GB reference machine and operation from
Windows ([ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md)). Reconciled with the delivered code on 2026-11-09: `setup.cmd`, `start.cmd`, `stop.cmd`, `restart.cmd`, `status.cmd`, `logs.cmd`, `scripts\lyrveil.cmd` with `models`, `import-model`, `backup`, `restore` and `test`, and `compose.yaml` with its five services and the one-shot download tool exist, and the `docker` level exercised them against test projects in the phase exits. The services have since run with the real models and GPU, in the `gpu` level and in the app; `setup.cmd` and `start.cmd` on a clean real installation are not recorded yet (P09.5). Sections that describe later behavior say so where they do.

## Requirements

| Item | Target | Reduced tier | Not supported |
| --- | --- | --- | --- |
| Windows | Windows 11 | Windows 11 | Other systems are untested |
| GPU | RTX 4070, 12 GB | Same | Under 10000 MiB of VRAM |
| Windows RAM | 32 GB | 16 GB | Under 16 GB |
| WSL2 `memory` | `24GB` | `12GB` | Docker sees under 11 GiB |
| WSL2 `swap` | `8GB` | `16GB` | |
| Free disk | 50 GB on the drive that holds Docker Desktop's data, usually `C:` | 40 GB | |
| Software | Docker Desktop with WSL2 backend, Git for Windows. No Linux distribution is needed | Same | |
| NVIDIA driver | CUDA driver version at least 13.0, Windows driver only | Same | A Linux NVIDIA driver inside WSL2 |

In the reduced tier, close other heavy programs during image generation. See [ADR 0027](decisions/0027-hardware-tiers-after-ram-upgrade.md).
Both tiers have the same default text profile, `rocinante-x-12b` ([Model catalog](models.md#defaults-and-how-they-can-change)).

### Disk use

| Item | Size |
| --- | --- |
| Default text model, both tiers: `TheDrummer_Rocinante-X-12B-v1-Q4_K_M.gguf` | 7.48 GB |
| Default image model: `NoobAI-XL-v1.1.safetensors` | 7.11 GB |
| Each optional profile | Its size in the [catalog](models.md) |
| KoboldCpp image | About 1.9 GB (1.89 GB measured on 2026-11-07) |
| ComfyUI image with PyTorch and CUDA | About 8 to 12 GB |
| Frontend, backend and orchestrator images | Under 1 GB |
| Speech image, optional | Not measured. The packages it installs are about 88 MB to download |
| The two optional speech models | 0.67 GB, only after `scripts\lyrveil.cmd models -Speech` |
| The optional model that reads pictures | 0.47 GB, only after `scripts\lyrveil.cmd models -Vision` |
| Application data | Grows with use. About 2 to 3 MB per **Rapida** image and 4 to 6 MB per **Alta** image |
| Exported backups | One file per day in the Windows backup folder, which keeps the newest 14 |

Images and volumes live in Docker Desktop's disk image under `%LOCALAPPDATA%\Docker\wsl`. Space freed inside it, for
example by deleting a model, may not return to Windows until Docker Desktop shrinks the image.

## First installation

Everything runs from Windows. Docker Desktop runs the containers in its own WSL2 virtual machine, which you never open.

### 1. Prepare Docker Desktop

Install Docker Desktop with the WSL2 backend, then update WSL from PowerShell:

```powershell
wsl --update
```

### WSL2 memory

The WSL2 default gives Docker half of the Windows memory. Create `%UserProfile%\.wslconfig` with the values for your tier.

For 32 GB:

```ini
[wsl2]
memory=24GB
swap=8GB
```

For 16 GB:

```ini
[wsl2]
memory=12GB
swap=16GB
```

Then apply it from PowerShell, and start Docker Desktop again. This stops all running containers:

```powershell
wsl --shutdown
```

Lyrveil's scripts never change this file. Preflight prints the right values when memory is too low.

### 2. Clone

Any folder on a local drive works. Live data never lives in this folder, so its speed does not matter
([ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md)).

```powershell
git clone https://github.com/AjimuZ/Lyrveil.git $env:USERPROFILE\Desktop\projects\lyrveil
```

```powershell
cd $env:USERPROFILE\Desktop\projects\lyrveil
```

### 3. Run setup

```powershell
.\setup.cmd
```

A double click on `setup.cmd` in Explorer works too.

### 4. Start

```powershell
.\start.cmd
```

Open `http://localhost:4200`.

## Use from a phone

Lyrveil can be opened from a phone or tablet on the same home Wi-Fi, as an app on its Home Screen. It stays local: the
phone talks to this computer over the home network, nothing goes through the internet, and away from home the app
does not open. Access is off until `.env` turns it on, and each device is paired once with a key
([ADR 0053](decisions/0053-lan-access-with-a-pairing-key.md), [Security](security.md#access-from-the-home-network)).

There are two ways. For the microphone go straight to [step 4](#4-turn-on-the-microphone): its command also does the part of
the computer of steps 1 to 3. Steps 1 to 3 alone give the app over plain HTTP, with nothing to install on the phone and no
microphone.

### 1. Turn on access from the home network

1. Find this computer's name on the home network. It is its Windows name in lowercase with `.local`, such as
   `home-pc.local`:

   ```powershell
   $env:COMPUTERNAME.ToLower() + '.local'
   ```

   Android before version 12 cannot resolve `.local` names: use the computer's IPv4 address there, ideally reserved
   for it on the router.
2. Make a key of 64 hexadecimal characters:

   ```powershell
   $bytes = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes); -join ($bytes | ForEach-Object { $_.ToString('x2') })
   ```

3. Set the three values in `.env` ([Configuration](configuration.md)):

   ```text
   LYRVEIL_BIND_ADDRESS=0.0.0.0
   LYRVEIL_LAN_ADDRESS=home-pc.local
   LYRVEIL_LAN_KEY=<the 64 characters>
   ```

4. Let the phone reach port 4200. Docker Desktop's own firewall rule may already allow it; if the phone cannot open
   the page, add a rule from a PowerShell window opened as administrator:

   ```powershell
   New-NetFirewallRule -DisplayName 'Lyrveil (home network)' -Direction Inbound -Protocol TCP -LocalPort 4200 -RemoteAddress LocalSubnet -Profile Private -Action Allow
   ```

5. Run `.\restart.cmd`.

The key is a password for your chats: keep it out of messages and screenshots. A new key unpairs every device. The
traffic is plain HTTP, so use this only on a home network you trust.

### 2. Add Lyrveil to the phone's Home Screen

With the phone on the same Wi-Fi, open `http://home-pc.local:4200` (your computer's name) in the browser, then:

- **iPhone, Safari:** **Condividi**, **Aggiungi alla schermata Home**, with **Apri come app web** on, then **Aggiungi**.
- **iPhone, Chrome:** the **Condividi** button in the address bar, **Aggiungi alla schermata Home**, with **Apri come
  app web** on, then **Aggiungi**.
- **Android, Chrome:** the menu (three dots), **Installa app** or **Aggiungi a schermata Home**.

The icon opens Lyrveil full screen, without the browser's bar (P14.4). An icon added before 2026-12-16 keeps the
browser's controls: remove it and add it again.

### 3. Pair the device

Open the icon. An unpaired device sees **Abbina questo dispositivo**: paste the pairing link
`http://home-pc.local:4200/api/v1/lan/pair/<key>` or the key alone, and tap **Abbina**. The app reloads and opens the
chats.

- The pairing lasts a year. Each browser and each Home Screen app keeps its own, so a browser and an icon on the same
  phone are paired separately, and an icon removed and added again is paired again.
- To get the key onto the phone, copy it from `.env` through a channel you trust, such as a note synced only between
  your own devices, and delete it there afterwards.
- On this computer, `http://localhost:4200` never asks for a key.

### 4. Turn on the microphone

A phone's browser gives the microphone only to a page over HTTPS. This step adds a second address,
`https://home-pc.local:4243`, beside the first one. It needs a **certificate**: a small file that proves to the phone that
the address really is this computer. This computer makes it, and you install it once on each phone
([ADR 0093](decisions/0093-https-on-the-home-network.md)). It is good only for this address, and the key that could sign
others is deleted at once.

The same steps are in the app, in **Impostazioni**, **Microfono dal telefono**: open it on the computer and follow it with
the phone in your hand. The menu names below are the Italian ones. Nothing of this has been tried on a real phone yet.

**On the computer**

1. Open PowerShell in the Lyrveil folder and run this command. It says what it is going to do, asks once, makes the
   certificate, writes what is missing in `.env` and restarts Lyrveil. `-CopyLink` also copies the pairing link, for the
   last step on the phone:

   ```powershell
   .\scripts\lyrveil.cmd phone -CopyLink
   ```

2. Leave the window open. It shows the address, where to download the certificate, and the certificate's **fingerprint**, a
   long number that no other certificate has.
3. Bring the pairing link to the phone through a channel you trust, such as a note synced only between your own devices.
   Whoever has the link can open your chats: delete it when the phone is paired.

**On an iPhone or iPad**

1. Open **Safari**, not another browser and not the Lyrveil icon, and go to
   `http://home-pc.local:4200/api/v1/lan/certificate`. Allow the download of the profile. *This brings the certificate to
   the phone. Another browser may not offer to install it.*
2. Within 8 minutes open **Impostazioni**, tap **Profilo scaricato**, then **Installa** at the top right, and follow the
   instructions. *This installs the certificate. After 8 minutes the iPhone
   [deletes the profile](https://support.apple.com/it-it/102400): start again from step 1.*
3. Open **Impostazioni**, **Generali**, **Info**, **Attendibilità certificati**, and turn on the switch beside Lyrveil. *An
   installed certificate is not trusted yet: [this switch](https://support.apple.com/it-it/102390) does that.*
4. In Safari open `https://home-pc.local:4243`. *This checks the certificate: the page opens without a warning and shows
   **Abbina questo dispositivo**.*
5. Tap **Condividi**, **Aggiungi alla schermata Home**, with **Apri come app web** on, then **Aggiungi**. Delete the old
   icon. *An icon keeps the address it was made from, and the old one has no microphone.*
6. Open the new icon, paste the pairing link and tap **Abbina**. *Each address and each icon has a pairing of its own, also
   on a phone that was already paired.*

**On an Android phone**

1. In Chrome open `http://home-pc.local:4200/api/v1/lan/certificate`. *The phone downloads the file `lyrveil.crt`.*
2. Open **Impostazioni**, **Sicurezza e privacy**, **Altre impostazioni di sicurezza**, **Crittografia e credenziali**,
   **Installa un certificato**, **Certificato CA**, and choose `lyrveil.crt`. *These are the
   [menus of a Pixel](https://support.google.com/pixelphone/answer/2844832?hl=it); on another phone look for "certificato"
   in **Impostazioni**. Android warns about this kind of certificate: confirm it only for this file.*
3. In Chrome open `https://home-pc.local:4243`, paste the pairing link and tap **Abbina**. *This checks the certificate and
   pairs the phone.*
4. In the menu with the three dots choose **Installa app** or **Aggiungi a schermata Home**. Delete the old icon.

To check the result, open **Impostazioni**, **Microfono dal telefono** on the phone: under **Su questo dispositivo** it says
that the page is secure.

**When it does not work**

| What you see | What to check |
| --- | --- |
| No address opens on the phone | The phone is on the same Wi-Fi, not on mobile data or a guest network. The computer is on and Lyrveil is started. Then the firewall: the command prints a rule for Windows, to run once in a PowerShell window opened as administrator. The rule holds only while Windows treats the home network as **Rete privata** |
| `http://` opens and `https://` does not | Run `.\scripts\lyrveil.cmd phone` again: it repairs what is missing. The firewall rule must name both ports, 4200 and 4243 |
| The phone does not find `home-pc.local` | Some phones and routers do not know these names. Use the IPv4 address of the computer: `.\scripts\lyrveil.cmd phone -Address 192.168.1.20`, better if the router keeps it reserved for the computer |
| **Profilo scaricato** is not there | More than 8 minutes passed, or the address was not opened in Safari. Download the certificate again |
| Lyrveil is not in **Attendibilità certificati** | The profile was downloaded and not installed: do step 2 |
| The browser says that the connection is not private or not secure | On an iPhone, the switch of step 3. Otherwise the phone has an old certificate: install the current one. Do not go on past the warning |
| The fingerprint on the phone differs from the one on the computer | It is not the certificate of this computer, or it is an old one. Do not install it, and download it again |
| **Abbinamento rifiutato** | The link is cut or old. Run the command again with `-CopyLink` |
| The page opens but has no microphone | Its address begins with `http://`. Open the new icon, or type `https://` |

**Later**

- The certificate lasts about two years. In the last 30 days the start and the page in the app say so: run
  `.\scripts\lyrveil.cmd phone`, which makes a new one, and install that on each phone (steps 1 to 3 on an iPhone, 1 and 2 on
  Android). The icon and the pairing stay. Remove the old one, on an iPhone in **Impostazioni**, **Generali**,
  **VPN e gestione dispositivi**.
- When the address of the computer changes, run the command with the new one in `-Address`. Each phone needs the new
  certificate, a new icon and a new pairing.
- `.\scripts\lyrveil.cmd phone -Off` turns HTTPS off. Then remove the certificate from the phones too.

[`scripts\lyrveil.cmd phone`](#scriptslyrveilcmd-phone) lists what the command does and its other options.

### Using it from the phone

- The computer must be on with Lyrveil started. The phone uses its models and data; nothing runs on the phone.
- Replies and images use the same queue as the computer: the graphics card serves one model at a time.
- If the pairing screen refuses a correct key, or a page says **Richiesta rifiutata: l'indirizzo di origine non è
  consentito**, the address differs from `LYRVEIL_LAN_ADDRESS`: open exactly that address, and pair there.

## Scripts

The root holds seven one-line entry points: `setup.cmd`, `start.cmd`, `stop.cmd`, `launch.cmd`, `restart.cmd`,
`status.cmd` and `logs.cmd`. Each runs `scripts\lyrveil.ps1` with Windows PowerShell 5.1, `-NoProfile
-ExecutionPolicy Bypass`, and passes its arguments. The bypass applies to that process only. `scripts\lyrveil.cmd <command>` runs the other commands:
`models`, `import-model`, `backup`, `restore`, `phone` and `test`.

Delivered so far: `scripts\lyrveil.cmd` and `scripts\lyrveil.ps1` with the `test` command ([Testing](testing.md#commands)),
the seven root entry points, `setup.cmd` with the parts listed under [`setup.cmd`](#setupcmd), and the lifecycle commands
in `scripts/lib/Lifecycle.psm1` with the parts listed under each of them below, `models` in
`scripts/lib/Models.psm1` ([Model downloads](#model-downloads)), and `import-model`, `backup` and `restore` in
`scripts/lib/DataFiles.psm1` (P01.6d, [`import-model`](#scriptslyrveilcmd-import-model),
[Backup and restore](#backup-and-restore)), and `phone` in `scripts/lib/Phone.psm1` (P24.1,
[`phone`](#scriptslyrveilcmd-phone)). An unknown command exits 1 with a message, and so does an unknown argument.

Questions go through `Read-Confirmation` in `scripts/lib/ConsolePrompt.psm1`. When standard input is not the console,
or PowerShell runs with `-NonInteractive`, it prints the question and answers no at once, so an unattended run never
proceeds by default and the command exits 5. Setup asks no question yet; `models` asks for license acceptance and before
`-Remove`, `restore` asks before it stops Lyrveil, and `phone` asks before it changes anything.

All scripts set `$ErrorActionPreference = 'Stop'` and `Set-StrictMode -Version Latest`, check `$LASTEXITCODE` after
every native command, are idempotent, and never delete persistent data.

| Exit status | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Unexpected failure |
| 2 | Preflight failed |
| 3 | Health check timed out |
| 4 | Model file missing or invalid |
| 5 | The user declined |

### `setup.cmd`

Options: `-Rebuild` and `-SkipModels`. `-AcceptModelLicenses` and `-VerifyModels` are planned and exit 1 today (see
below).

1. Check Git, Docker, Compose, the memory Docker sees, and free space on the drive that holds Docker Desktop's data.
2. Create `.env` if missing, with a new token, and limit its access to the current Windows user with `icacls`.
3. Create the volumes `lyrveil-data` and `lyrveil-models` if missing, with the label `io.lyrveil.volume`. Set their
   owner to UID and GID 10001 once, with a container that has no network and only `CAP_CHOWN`.
4. Build images: `docker compose --profile ai --profile tools --profile https build <services>`, for the services that
   Lyrveil needs and for `lyrveil-https`, then the same for `lyrveil-speech` alone, which is optional. The Docker CLI
   reads the build context directly from the Windows folder.
5. Pick the default text profile from the memory Docker sees ([ADR 0027](decisions/0027-hardware-tiers-after-ram-upgrade.md)).
   Show the licenses of the default profiles and ask for acceptance. See [Licensing](licensing.md#models).
6. Download and verify the default profiles, as in [Model downloads](#model-downloads).
7. Write default launch files into the data volume if missing, with the default text profile.
8. Create the containers that the orchestrator starts, without starting them: `docker compose --profile ai create lyrveil-llm lyrveil-image lyrveil-downloader`.

Running it again repeats only what is missing.

Delivered in P01.6a, in `scripts/lib/Setup.psm1` ([evidence](verification/2026-11-06-setup.md)):

- Step 1 runs the six rows that setup judges in [Preflight checks](#preflight-checks). Any failure prints its advice and
  exits 2 before anything is changed.
- Step 2 copies `.env.example` to `.env` with a new token of 32 random bytes in hex. The file is written under a
  temporary name, `icacls` removes every other entry, inherited or not, and grants only the current user's SID, then it is renamed.
  An existing `.env` is never read or changed.
- Step 3 creates the volumes. A volume that exists without the label stops setup with exit status 2 and is left
  untouched, because setup did not create it.
- Step 4 builds only when an image of the Compose file is missing, or always with `-Rebuild`. The image of
  `lyrveil-https` is built with the others but does not count as missing, because an installation without HTTPS is
  complete: the [`phone`](#scriptslyrveilcmd-phone) command builds it when it needs it.
- Since P24.2 ([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) step 4 builds the speech image
  apart and last, when it is missing or with `-Rebuild`. When that build fails, for example without the Internet, setup
  prints `WARNING  lyrveil-speech: its image was not built`, goes on, and still exits 0. Its script tests passed on
  2026-12-25; a real `setup.cmd` has not done it yet.
- The owner of step 3 is set after step 4, because the one-off containers use the local backend image and never pull.
  A first container with no capability reads the owner of each volume root. Only when it is not `10001:10001`, a
  second container with no network, a read-only root and only `CAP_CHOWN` changes it. Files inside are never changed.
  Since 2026-12-09 the same step also handles the folders `llm`, `image` and `image/checkpoints` of the models volume,
  and since P27.1 `image/diffusion_models`, `image/text_encoders` and `image/vae`, written and not yet run,
  which `compose.yaml` mounts as volume subpaths: a missing one is created by a container that runs as `10001:10001`
  with no capability, and one with another owner gets `10001:10001` from the `CAP_CHOWN` container. Docker creates a
  missing subpath as root when step 8 creates a runtime container, and the models command could then not write into it.
  Since P27.3 the same holds for `downloads` of the data volume, which the backend writes into.
- Step 8 creates the containers of `lyrveil-llm` and `lyrveil-image` with `docker compose create`, which are in
  `compose.yaml` since P02.1 and P05.1, and does not start them. Only a Compose file without them, such as a test
  project's, makes it print that they are not in the Compose file. Since P27.3 it creates `lyrveil-downloader` too.
- Steps 5 to 7 are not delivered in setup, as of 2026-12-15: the models command does licenses and downloads (P01.6c),
  and the model catalog is in the backend image since P02.1a, but setup does not call either. Setup prints that nothing
  was downloaded and points at the app, whose chat list offers the missing models (P27.4), and at
  `scripts\lyrveil.cmd models`. `-AcceptModelLicenses` and `-VerifyModels` exit 1 with
  `Setup does not download models` or `Setup does not verify models` and the models command that does it, and
  `-SkipModels` is accepted. After setup a user downloads the files from the app, or with `scripts\lyrveil.cmd models`,
  and accepts the licenses in either.

### Model downloads

`scripts\lyrveil.cmd models` runs the one-shot `lyrveil-models` service of the `tools` profile. Its container and the
one of the [downloads from the app](#downloads-from-the-app) are the only ones that download, and it mounts only the
models volume. URLs, sizes and hashes come from
`config/model-catalog.json`, which is part of the backend image ([Model catalog](models.md#catalog-file)). Text files go
to `llm/` in the volume, image checkpoints to `image/checkpoints/`, and each speech or vision profile to a folder of its
own, `speech/<profile>/` or `vision/<profile>/`. The files of an [image profile that has
several](models.md#image-profiles-with-several-files) go to `image/diffusion_models/<profile>/`,
`image/text_encoders/<profile>/` and `image/vae/<profile>/`.

| Option | Downloads |
| --- | --- |
| None | The default text and anime image profiles of the machine's tier: 14.58 GB on both tiers |
| `-Model <id>` | One profile from the catalog. Repeatable. Asks for license acceptance unless `-AcceptModelLicenses` is given. It is the way to the realistic image model, 7.11 GB: `-Model juggernaut-xl-ragnarok`, and to the second choices, `-Model anima-aesthetic-v1.1` for anime, 5.63 GB, and `-Model juggernaut-moss-v1` for realistic characters, 13.01 GB |
| `-Speech` | The two optional [speech profiles](models.md#speech-profiles), 0.67 GB. Asks for license acceptance like `-Model` |
| `-Vision` | The optional [vision profile](models.md#vision-profile), 0.47 GB. Asks for license acceptance like `-Model` |
| `-All` | Every profile allowed on the machine's tier, every image profile, the speech profiles and the vision profile included |
| `-List` | Prints the catalog with sizes, licenses and local state. Downloads nothing |
| `-Verify` | Recomputes the hash of every present file. Downloads nothing |
| `-Remove <id>` | Deletes the files of a profile that is not active. Asks for confirmation |

Behavior, in Python with the standard library only:

1. Show the required space for the chosen files and compare it with free space. Stop if insufficient.
2. Skip a file when `/models/.verified.json` records the same size and modification time and a matching hash.
3. Download to `<file>.part` with HTTP range requests, TLS verification, redirects only to HTTPS, and 5 retries 5 s
   apart. Revisions are pinned, so a resume cannot mix two versions.
4. Check the size, then compute the SHA-256.
5. On a mismatch, keep nothing: delete the `.part` file and exit 4.
6. Move to the final name atomically and update `/models/.verified.json`.

No account or token is needed, because every catalog repository is public and not gated. Downloads are independent of
image builds, and weights never enter an image.

Delivered in P01.6c, in `scripts/lib/Models.psm1` and `backend/src/lyrveil/tools/models.py`
([evidence](verification/2026-11-07-models.md)). `config/model-catalog.json` entered the image with P02.1a, which was not run through this command
against the real catalog: the behavior below was verified only with a test catalog and a local HTTPS server
(T-DCK-11), and nothing was downloaded from the Internet.

- The command checks Docker (exit 2), then that the models volume exists with the label and the backend image is
  present (exit 2, run `setup.cmd`). The tier is `target` when Docker sees at least 20 GiB and `reduced` otherwise,
  also when the memory cannot be read.
- The tool runs with `docker compose --profile tools run --rm --no-deps -T lyrveil-models`, on the network
  `lyrveil-download` only, as `10001:10001` with a read-only root.
- Before any download the command prints each profile still to fetch, with its size, file, license name and URL, and
  the total, then asks once. With `-AcceptModelLicenses` it does not ask. When the answer is no, or nobody can answer,
  it exits 5 and no request is sent. Profiles already verified need no acceptance. The tool itself refuses to download
  without `--accept-licenses`, also with exit status 5.
- A present file of the right size without a record is hashed and kept when it matches. Free space is compared with
  the bytes still missing, `.part` files counted, and too little space exits 2 before any request.
- Only `https://` URLs are opened, with certificate and host name checks; the opener has no handler for other schemes,
  and the tool follows up to 10 redirects itself, each only to HTTPS, keeping the `Range` header. A server that
  ignores the range restarts the file. An HTTP status other than 408, 429 or 5xx, a refused redirect or a certificate
  error fails at once with exit status 1. A server that refuses the range, or goes on from another byte, restarts the
  file too. A wrong size or hash and a full disk delete the `.part` file. Every other failure leaves it (P27.3), an
  interrupted process included: the next run resumes from it, and `-List` says how much is there.
- One command at a time changes the volume (P27.3). A download, `-Verify` and `-Remove` hold a lock on
  `/models/.lock`, and so does a download from the app. The other one exits 1 and says so. The kernel ends the lock with
  the process, so there is nothing to clean after a crash.
- `-List` prints every catalog profile with kind, size, state (`missing`, `present, verified`, `present, not verified`
  or `present, wrong size`) and license, and marks the tier's defaults and the profiles above the tier. It reads the
  sizes and `.verified.json` only and hashes nothing. A speech or vision profile is marked as optional, and a profile
  that has only some of its files shows `some files missing`.
- `-Verify` hashes every present catalog file and rewrites `.verified.json`. A file that differs loses its record, is
  kept for the user to replace, and makes the command exit 4.
- `-Remove <id>` refuses the active profiles with exit status 1. Until the launch file (P02) and the image setting
  (P05) exist, the active profiles are the defaults of the tier. For any other profile with a file it asks, then
  deletes the file, its `.part` file and its record; no answer exits 5 and deletes nothing. Since P27.3 it also removes
  what an unfinished download left of a profile that has no file yet.
- `-List`, `-Verify`, `-Remove`, `-Model`, `-Speech`, `-Vision` and `-All` exclude each other, except that `-Model` can
  be repeated. A conflict, an unknown option or an unknown profile exits 1.
- `-Speech` (P24.3, [ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) downloads each file of a
  profile by itself: a file already verified is skipped, and an interrupted one resumes. Without `-Speech`, `-Model` or
  `-All` no speech profile is downloaded. Its unit tests passed on 2026-12-25; the `docker` test has not run, and the
  real files have not been downloaded with the command.
- `-Vision` (P29.3, [ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)) does the same with the one
  file of the vision profile, which comes only with `-Vision`, `-Model wd-swinv2-tagger-v3` or `-All`. Written, not yet
  run: neither its tests (T-MOD-11) nor a download of the real file.

#### A model that left the catalog

Lyrveil never deletes the file of a model that left the catalog, and `-Remove` no longer knows its identifier. The file
shows on **Modelli AI** under **Aggiungi file locale**, where it can be registered and used as a custom model. To get its
space back, delete it by name. For the two Illustrious checkpoints, which left on 2026-12-24
([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)):

```powershell
docker run --rm --network none -v lyrveil-models:/models --entrypoint rm lyrveil/backend:local -v /models/image/checkpoints/Illustrious-XL-v2.0.safetensors
docker run --rm --network none -v lyrveil-models:/models --entrypoint rm lyrveil/backend:local -v /models/image/checkpoints/Illustrious-XL-v1.0.safetensors
```

A file that is not there gives `No such file or directory`, and nothing else happens. The command has not been run.

### Downloads from the app

The app downloads a model of the catalog with the same tool, in the container `lyrveil-downloader` ([ADR 0107](decisions/0107-download-models-from-the-app.md)). Setup
creates it and only the orchestrator starts it. Written with P27.3. Its tests passed with a stand-in; the container
itself has not run yet.

- The tool runs with the command `requested`. It reads `downloads/request.json` of the data volume, mounted read-only at
  `/run/lyrveil`, and nothing else of the app:

  ```json
  {
    "schema_version": 1,
    "request_id": "0b0b5f0e-9f5c-4a53-8a55-1a6f3f0d2c11",
    "action": "download",
    "profiles": ["noobai-xl-1.1"]
  }
  ```

  `action` is `download` or `discard`, and `profiles` has 1 to 16 identifiers. Other keys are for the backend, and the
  tool ignores them. The addresses, paths, sizes and hashes come from the catalog of the image.
- It writes how far it is in `/models/.download.json`, replaced as a whole at most once a second, and always at the end:

  ```json
  {
    "schema_version": 1,
    "request_id": "0b0b5f0e-9f5c-4a53-8a55-1a6f3f0d2c11",
    "state": "running",
    "error": null,
    "profiles": [
      {"id": "noobai-xl-1.1", "state": "downloading", "done_bytes": 2147483648, "total_bytes": 7105349958}
    ]
  }
  ```

  `state` is `running`, `completed`, `failed` or `discarded`. A profile is `waiting`, `downloading`, `checking`, `ready`
  or `failed`. `error` is a code: `NO_INTERNET`, `SERVER_ERROR`, `REDIRECT_REFUSED`, `CERTIFICATE_REFUSED`,
  `WRONG_FILE`, `NO_SPACE`, `UNKNOWN_PROFILE`, `BUSY` or `DOWNLOAD_FAILED`. With `NO_SPACE` found before the first byte,
  `required_bytes` and `free_bytes` are there too. A container that is stopped writes nothing more, so its last state
  stays `running`.
- `discard` deletes the `.part` files of the profiles, and the finished files of a profile with several files that is
  not whole. A profile that is whole stays.
- The backend writes a new identifier for each start of the container and keeps the request until the download ended, so
  after a restart it finds an open download: `paused` in the request, or interrupted when the container does not run. It
  never starts one by itself. It refuses to start one, or to go on, when less than 1 GiB would be left on the disk of
  Docker, where the chats are too ([API](api.md#jobs-scheduling-notifications-settings-data)).
- `.\scripts\lyrveil.cmd logs lyrveil-downloader` shows the same lines as the command. They hold the names of the
  models and nothing of the chats.

### `scripts\lyrveil.cmd import-model`

`scripts\lyrveil.cmd import-model <file>` copies a model file from Windows into the models volume, for a
[custom profile](models.md#custom-profiles). A `.gguf` goes to `llm/`, a `.safetensors` to `image/checkpoints/`. The
copy runs in a container with no network and the file's folder mounted read-only. Other extensions, names outside
`^[A-Za-z0-9._-]{1,128}\.(gguf|safetensors)$` and names already present are refused. The file is then registered in
**Impostazioni > Modelli AI**.

Delivered in P01.6d, in `scripts/lib/DataFiles.psm1` and `backend/src/lyrveil/tools/import_model.py`
([evidence](verification/2026-11-07-data-files.md)). Registration in **Impostazioni > Modelli AI** came with P06.6.

- The command takes exactly one file, relative to the current folder. A missing file, another extension (matched with
  case, so `.GGUF` is refused) and a name outside the pattern exit 1 before any Docker call. So does a folder that a
  Docker mount cannot carry: not on a drive, or with a comma or a double quote.
- Docker not running, a models volume that is missing or has no `io.lyrveil.volume` label, and a missing backend image
  exit 2.
- The copy runs `python -m lyrveil.tools.import_model` from the local backend image with `docker run --network none
  --read-only --cap-drop ALL`, as `10001:10001`, with the file's folder mounted read-only at `/import` and the models
  volume at `/models`. The tool imports the standard library only. It refuses a name already in the target folder
  (exit 1), compares the size with the free space (exit 2), copies to a hidden temporary name, then hard-links it to
  the final name, which fails when that name appeared meanwhile, so no file is ever replaced. It prints the size and
  the SHA-256, and leaves nothing behind on a failure.

### `start.cmd`

1. Verify Docker. Exit 2 with instructions if Docker Desktop is not running.
2. Verify Compose at least v2.30, and Engine API at least 1.45, which adds volume subpaths.
3. Verify GPU support with `docker compose run --rm --no-deps lyrveil-orchestrator python -m lyrveil_orchestrator.preflight`, which reads NVML and Docker facts. On a first run the image does not exist yet, so step 5 runs first and this check follows it.
4. Check that both volumes exist and carry the label.
5. Run setup if `.env`, volumes, images or a container that the orchestrator starts are missing.
6. Check the files of the active profiles, presence and exact size, with `docker compose run --rm --no-deps lyrveil-backend python -m lyrveil.cli preflight` (not delivered: see below). A full hash only runs through `scripts\lyrveil.cmd models -Verify`.
7. Start core services: `docker compose up -d --no-build lyrveil-backend lyrveil-orchestrator lyrveil-frontend`.
8. Wait up to 120 s for health checks, and longer while the backend [backs up the data for a
   migration](#backup-and-restore). Exit 3 with the last logs on failure. Then start the optional speech service, without
   waiting for its health: `docker compose up -d --no-build lyrveil-speech`.
9. The active text model starts automatically: the orchestrator's default mode is `llm`. Wait up to 300 s for `LLM_READY`. On timeout, print a warning and continue, because the app works for reading and editing.
10. Start `lyrveil-https`, only when `LYRVEIL_HTTPS_PORT` is set, and warn when it cannot start.
11. Copy backups missing from the [Windows backup folder](#backup-and-restore).
12. Show `Lyrveil è pronto: http://localhost:4200` with any warnings.

Delivered in P01.6b, in `scripts/lib/Lifecycle.psm1` ([evidence](verification/2026-11-06-lifecycle.md)). It takes no
option.

- Steps 1 and 2 run the rows of [Preflight checks](#preflight-checks) that the scripts judge, except Git: Docker daemon,
  Compose, Engine API, memory seen by Docker and free disk. A failure exits 2.
- Step 5 runs before step 4 so that a clean installation passes: when `.env`, a volume, an image or a container that
  the orchestrator starts is missing, start lists what is missing and runs setup, and returns setup's status if setup fails. Step 4 then
  prints the data and models volume rows. A volume without the label exits 2 without running setup.
- Step 3 runs the orchestrator's preflight in a one-off container with `docker compose run --rm --no-deps -T`. A failed
  row, or Docker failing to run the container, exits 2. This step has not run against a real GPU yet: the tests skip it.
- Step 7 starts `lyrveil-backend`, `lyrveil-orchestrator` and `lyrveil-frontend` with `docker compose up --detach
  --no-build --wait --wait-timeout 120` (since 2026-12-15, [ADR 0056](decisions/0056-start-the-orchestrator-and-write-the-image-launch-file.md)).
  Before, start left the orchestrator stopped with a warning, so no reply and no image was generated until it was
  started by hand. The orchestrator waits for a healthy backend (`depends_on` in `compose.yaml`), which has written both
  [launch files](configuration.md#launch-files) by then, and loads the text runtime as soon as it runs.
- Step 8: a service that is unhealthy, or not healthy within 120 s, exits 3 with the last 50 log lines of the three
  services. When the log of the backend's last run has `migration_backup_started` and it has not given up, start says so
  and waits again, up to five more times (P25.18). Once the backend is healthy the update is over, so the other services
  get one more wait and no other. After the health checks, start sends a GET to the published port of the frontend on
  `127.0.0.1` and exits 3 if it does not answer.
- Steps 6 and 9 are not delivered in `start.cmd`, as of 2026-12-15: the file check needs a `preflight` command that
  `lyrveil.cli` does not have yet (the backend's `ModelFiles` can measure the files, but no script calls it), and the
  wait for `LLM_READY` needs a command that reads the orchestrator's state. Each prints a `WARNING` line and never fails
  the start: `Model files: not checked, because start.cmd has no model file check yet` and `Text model: not waited
  for: the orchestrator loads it in the background, and a reply waits until it is ready`.
- The speech service of step 8 (P24.2, [ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) never
  fails the start. When its image is missing, as after an update without `setup.cmd`, start does not run setup for it:
  it prints `WARNING  lyrveil-speech: not started, because the image lyrveil/speech:local is missing` and says how to
  build it. When Compose cannot start the container, it prints a warning with the exit status of Compose. Otherwise it
  prints `PASS     lyrveil-speech: started, and its health is not waited for`, and `status.cmd` shows the health.
  Its script tests passed on 2026-12-25; a real `start.cmd` has not done it yet.
- Step 10 (P24.1) is `Invoke-HttpsStart` of `scripts/lib/HomeNetwork.psm1`. A one-off container reads the state of the
  certificate for `LYRVEIL_LAN_ADDRESS`. When it is good, `docker compose --profile https up --detach --no-build
  --no-deps --wait --wait-timeout 120 lyrveil-https` starts the service. A certificate that is missing, expired or made
  for another address, an image that was never built and a port that is taken each print one `WARNING  HTTPS for phones`
  line, which names the `phone` command, and never fail the start. A certificate that ends within 30 days serves, with a
  warning that holds the day. With the port empty the step does nothing. Its script tests passed on 2026-12-25; a real
  `start.cmd` has not done it yet.
- Step 11 (P03.7b) runs `python -m lyrveil.cli export-backups` as the `backup` command does, and prints
  `PASS     Backups: the newest backups of the data volume are in <folder>`. An invalid `LYRVEIL_BACKUP_DIR` or
  `LYRVEIL_BACKUP_KEEP`, a missing data volume or image, or a failed copy prints a `WARNING` line instead and never
  fails the start.
- Step 12 prints a summary of the warnings, then the ready line as the last line. The URL uses the port that the
  Compose file publishes, 4200 by default.

### `stop.cmd`

1. `python -m lyrveil.cli drain --timeout 60` inside the backend: pauses the queue and lets a running reply finish.
2. `POST /v1/drain` to stop the runtime and verify release.
3. Copy backups missing from the Windows backup folder.
4. `docker compose --profile ai --profile https stop --timeout 40`.

It succeeds when services are already stopped. It never runs `down -v`, and the volumes are external, so even that
command would keep them.

Delivered in P01.6b: step 4, which keeps the containers, and in P03.7b step 3, the same copy as step 11 of start,
which warns and never fails the stop. Delivered in P06.5 ([Safe shutdown](gpu-orchestration.md#safe-shutdown)): steps 1
and 2, each with `docker compose exec -T lyrveil-backend python -m lyrveil.cli ...`. Step 2 is
`python -m lyrveil.cli drain-gpu --timeout 90`, which sends `POST /v1/drain` with the backend's control token and
waits for `IDLE`. Both run only while the backend is running; otherwise stop prints
`PASS     Queue drain: the backend is not running, so no job runs`. A step that exits with another status than 0 prints
a `WARNING` line and the stop goes on: a job still running is cut by step 4 and recovered at the next start, and the
runtimes are stopped by step 4. When the orchestrator does not answer, for example after it was stopped by hand, step
2 warns. When step 4 fails after a drain, stop runs `python -m lyrveil.cli resume`, so the services that still run
answer again. The next start resumes the queue by itself. Stop never runs `docker compose down` in any form. It exits
0 when the services are stopped, also when they were stopped already or Docker is not running, and 1 when
`docker compose stop` fails or an argument is given.

### `launch.cmd`

One double-click for everyday use: it builds, starts, opens Lyrveil in a window of its own, and stops everything when
that window closes. A shortcut to it on the desktop works too. Steps, in `scripts/lib/Launch.psm1`:

1. Start the guard: a hidden Windows PowerShell with no console, which waits for the launch to end. If the console is
   closed, or the launch is ended in any other way before step 6, the guard closes the app window and runs `stop.cmd`
   itself, with its output in `lyrveil-launch-guard.log` in the temporary folder.
2. When Docker does not answer, start Docker Desktop and wait up to 240 s for it.
3. `setup.cmd -Rebuild`: the images are built again, from Docker's cache when nothing changed, so a pulled update is
   always in use.
4. `start.cmd`.
5. Open the app's URL in an Edge `--app` window, or Chrome's, with a private profile in
   `%LOCALAPPDATA%\Lyrveil\launch-window`, and wait until that window is closed. Without Edge and Chrome it opens the
   default browser and waits for Enter in the console instead.
6. `stop.cmd`, then `docker desktop stop` when step 2 started Docker Desktop; a Docker Desktop that was already running
   is left running.

When step 2, 3 or 4 fails, launch still runs step 6, prints the failure and waits for Enter, so the message stays on
screen. It returns the status of setup or start when one of them failed, 1 when Docker Desktop did not answer, and
otherwise the status of stop. It takes no option. Added on 2026-12-16; the guard and the window were tried on Windows 11
with the app window closed with X and with the launch console ended, against a test folder, and the flow by the Pester
tests of `tests/scripts/Launch.Tests.ps1`.

### `restart.cmd`

`stop.cmd` followed by `start.cmd`.

Delivered in P01.6b. It returns the status of stop when stop fails, and the status of start otherwise.

### `status.cmd`

Prints services and health, GPU state, VRAM, queue sizes, active model, launch level, model verification, disk use and the URL. Option `-Json` gives machine-readable output.

Delivered in P01.6b: every service of the Compose file except the one-shot tools, with its state (`missing` when it has
no container) and health, the URL and whether it answers, whether Lyrveil is ready (backend, orchestrator and frontend
running and healthy, and the URL answering; the orchestrator counts since 2026-12-15), and the free space on the drive
of `%LOCALAPPDATA%`. `started_by_start` is true for those three services, for the speech service and for `lyrveil-https`,
and false for the runtimes and the downloader, which the orchestrator starts when it needs them; the text output marks them so.
`lyrveil-https` is in the list only while `LYRVEIL_HTTPS_PORT` is set. `optional` is true for the speech service and for
`lyrveil-https`: Lyrveil is ready without them, and the text output marks them `(optional)` (P24.2). GPU state, VRAM, queue sizes, active
model, launch level and model verification are not reported, as of 2026-12-15: the orchestrator, the job queue and the
model settings hold them, but `status.cmd` does not read them. The text output prints a `WARNING` line for each, and the
JSON has them as `null` with the reasons in `warnings`. The same data is on the **Risorse AI** screen.

```json
{
  "project": "lyrveil",
  "url": "http://localhost:4200",
  "app_answers": true,
  "ready": true,
  "services": [{"name": "lyrveil-backend", "state": "running", "health": "healthy", "started_by_start": true, "optional": false}],
  "gpu": null,
  "queues": null,
  "active_model": null,
  "model_verification": null,
  "disk": {"drive": "C:", "free_bytes": 123456789},
  "warnings": ["Queue sizes: not read by status.cmd yet. The Risorse AI screen shows them"]
}
```

It exits 0 when it printed the report, whatever the state of the services, and 2 when Docker is not running; with
`-Json` it then prints `{"docker_reachable": false}`.

### `logs.cmd`

```powershell
.\logs.cmd
.\logs.cmd lyrveil-backend -Follow
.\logs.cmd lyrveil-orchestrator -Since 10m
```

A thin wrapper around `docker compose logs`. Logs hold no private text. `lyrveil-frontend` lists each request without its
query string. A request that the backend did not answer has status 502 or 504 there and no reason; look for it in the log
of `lyrveil-backend`.

Delivered in P01.6b with `-Follow`, `-Since <time>` and `-Tail <lines>`, and any number of service names. It exits 0
when Compose succeeds, 1 on an unknown argument, an option without its value or a Compose failure such as an unknown
service, and 2 when Docker is not running.

### `scripts\lyrveil.cmd phone`

Turns on HTTPS for the phones of the home network ([ADR 0093](decisions/0093-https-on-the-home-network.md)).

```powershell
.\scripts\lyrveil.cmd phone                          # Turn it on, or repair it
.\scripts\lyrveil.cmd phone -CopyLink                # The same, then copy the pairing link to the clipboard
.\scripts\lyrveil.cmd phone -Address 192.168.1.20    # Use this name or IPv4 address of the computer
.\scripts\lyrveil.cmd phone -Renew                   # Make a new certificate now
.\scripts\lyrveil.cmd phone -Status                  # Only tell the state
.\scripts\lyrveil.cmd phone -Off                     # Turn it off
```

Written with P24.1, in `scripts/lib/Phone.psm1`. Its script tests passed on 2026-12-25; the command has not run on a
real installation yet. It needs a completed `setup.cmd`. Without options:

1. It chooses the address: `-Address`, else `LYRVEIL_LAN_ADDRESS`, else the name of the computer in lowercase with
   `.local`. A name with a character that a network name cannot hold, such as an underscore, exits 1 and asks for
   `-Address`.
2. It prints what it is going to do and asks once. When nothing is to be changed it asks nothing.
3. It builds the image of `lyrveil-https` when it is missing, as on an installation from before P24.1.
4. It makes the certificate when there is none for the address, when it ends within 30 days, or with `-Renew`:
   `python -m lyrveil.tools.lan_certificate make <address>` in a container with no network and only the data volume. The
   container of the service is removed first, because nginx reads the certificate only when it starts: a run cut here
   leaves no service with the old certificate.
5. It writes in `.env` only what is missing: `LYRVEIL_LAN_ADDRESS`, a new `LYRVEIL_LAN_KEY`, `LYRVEIL_BIND_ADDRESS=0.0.0.0`
   in place of loopback, and `LYRVEIL_HTTPS_PORT=4243` (4244 when HTTP uses 4243). Every other byte of the file stays, and
   so do its access rights. The new key is named and never printed.
6. It runs `restart.cmd` when `.env` changed, otherwise `start.cmd` when HTTPS does not work yet.
7. It asks the running app, with `GET /api/v1/lan`, whether it serves the address, then prints the address, the SHA-256
   fingerprint, the last day of the certificate, the firewall command for both ports and the steps on the phone.

A step that fails stops the command, and the next run goes on from there. Until step 5 the `.env` is as it was. When a
certificate cannot be made, the old one stays in place and a service that was running starts again with it.

- `-CopyLink` puts `https://<address>:<port>/api/v1/lan/pair/<key>` on the Windows clipboard. The link opens your chats to
  whoever has it.
- `-Status` changes nothing. It prints the address, the state of the certificate and of the service, and whether the app
  answers with these settings.
- `-Off` asks once, empties `LYRVEIL_HTTPS_PORT`, removes the container of the service and restarts Lyrveil when it runs.
  The certificate and the address over HTTP stay.

It exits 0 on success, 1 on a wrong argument or a failed step, 2 when `.env`, the data volume or the backend image is
missing or Docker is not running, 3 when the address does not work at the end while the rest of Lyrveil does, 5 when the
user declined, and with the status of stop or start when they fail.

## Preflight checks

The same checks run in `start.cmd` and in `GET /system/preflight`.

| Check | Pass | Warning | Failure |
| --- | --- | --- | --- |
| Docker daemon | Reachable | | Unreachable |
| Compose | At least v2.30 | | Older |
| Engine API | At least 1.45, for volume subpaths | | Older |
| GPU in container | NVML works | | NVML fails |
| CUDA driver version | At least 13.0 | | Older |
| Total VRAM | At least 11000 MiB | 10000 to 10999 MiB | Under 10000 MiB |
| Free VRAM | At least 9000 MiB | Under 9000 MiB. Below 6000 MiB the model waits until memory is free, so startup continues | Never a failure, because other programs can free memory later |
| Memory seen by Docker | At least 20 GiB | 11 to 19.9 GiB | Under 11 GiB |
| Free disk | At least 20 GiB | 5 to 19.9 GiB | Under 5 GiB |
| Data volume | `lyrveil-data` exists with the label | | Missing |
| Models volume | `lyrveil-models` exists with the label | | Missing |
| Model files | Exact size | | Missing or wrong size |

The scripts read free disk on the Windows drive. The app reads free space inside Docker's disk image.

The orchestrator judges four rows: GPU in container, CUDA driver version, total VRAM and free VRAM, in
`orchestrator/src/lyrveil_orchestrator/preflight.py` (P01.4c). `python -m lyrveil_orchestrator.preflight` prints one
line per row, such as `WARNING  Free VRAM: 7000 MiB, under 9000 MiB: ...`, or the report of
[`GET /v1/preflight`](api.md#control-api) with `--json`. It exits 0 when no row fails, warnings included, and 1 when a
row fails. When NVML fails, the three other rows fail too, as not checked, because a value that was never read cannot
pass. These rules are unit-tested with a fake probe; the command has not yet run against the real card.

`setup.cmd` judges six rows in `scripts/lib/Setup.psm1` (P01.6a): Git, Docker daemon, Compose, Engine API, memory seen
by Docker and free disk. It prints them in the same format, with the advice for each failure on the next line, such as
the `.wslconfig` values for the machine's RAM when memory is too low. A row that needs the daemon fails as not checked
when the daemon is unreachable. `start.cmd` judges the same rows except Git, then the data and models volume rows in
`scripts/lib/Lifecycle.psm1` (P01.6b), and runs the orchestrator's four rows in a container. The model file row is
not delivered: the backend lists the model files (`ModelFiles`, used by the models screen) but `start.cmd` has no row for them.

The memory failure can be overridden with `LYRVEIL_ALLOW_LOW_MEMORY=true`. That setup is unsupported, and image generation may fail.

## Reference Compose file

`compose.yaml` holds the three core services, the four networks of [ADR 0003](decisions/0003-service-topology-and-networks.md)
that they use, and the two external volumes (P01.2), and, since P01.6c, the `lyrveil-models` service of the `tools`
profile with the network `lyrveil-download`, as below, and, since P27.3, `lyrveil-downloader`, as below and not yet run, and, since P02.1, the text runtime `lyrveil-llm` of the `ai`
profile, exactly as below. Since P05.1 the same profile holds the image runtime `lyrveil-image`. Both have
run with the GPU and their models ([evidence](verification/2026-11-25-gpu-mode-switches.md)). Images are built locally, and
`pull_policy: never` keeps runtime fully offline. `lyrveil-models` has run only in the T-DCK-11 test project, against
a local HTTPS server. Since P24.2 it also holds the optional speech service, `lyrveil-speech`, exactly as below; no
container of it has started yet.

`docker compose config --quiet` and `docker compose build` pass for the three core services. Their containers and health
checks run in the `docker` level, and with the GPU and the Docker socket in the real app
([evidence](verification/2026-12-16-p16-1-real-app.md)).

`lyrveil-https`, of the profile `https`, was written with P24.1. Its image served the test project of the `e2e` level on
2026-12-25 (`lan-https.spec.mjs`); the service of `compose.yaml` itself has not run yet.

Differences between `compose.yaml` and the file below, all in the core services:

- `env_file` is `{path: .env, required: false}`, so `config` and `build` work before `setup.cmd` has created `.env`.
  Without `.env` the backend stops with exit status 78 and names `LYRVEIL_CONTROL_TOKEN`.
- The backend and orchestrator builds name `target: runtime`, because the last stage of `orchestrator/Dockerfile` would
  otherwise be the test stage.
- The `runtime` stage of `orchestrator/Dockerfile` starts `python -m lyrveil_orchestrator.main`, which serves the
  control API on port 8100 (P02.6c). `tests/docker/Orchestrator.Tests.ps1` starts it under this service's user,
  hardening and health check, without the Docker socket or a GPU, and sees it become healthy. It has not run with the
  socket and a GPU yet. The stage `fake-runtime` of the same file is for `compose.test.yaml` only.

```yaml
name: lyrveil

x-common: &common
  init: true
  security_opt: ["no-new-privileges:true"]
  cap_drop: ["ALL"]
  pull_policy: never
  logging:
    driver: json-file
    options: {max-size: "10m", max-file: "5"}

services:
  lyrveil-frontend:
    <<: *common
    container_name: lyrveil-frontend
    image: lyrveil/frontend:local
    build: {context: ., dockerfile: frontend/Dockerfile}
    restart: unless-stopped
    user: "10001:10001"
    read_only: true
    tmpfs: [/tmp]
    ports: ["${LYRVEIL_BIND_ADDRESS:-127.0.0.1}:${LYRVEIL_HTTP_PORT:-4200}:8080"]
    networks: [lyrveil-edge, lyrveil-app]
    depends_on:
      lyrveil-backend: {condition: service_healthy}
    healthcheck:
      test: ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 10s

  lyrveil-https:
    <<: *common
    profiles: [https]
    container_name: lyrveil-https
    image: lyrveil/https:local
    build: {context: ., dockerfile: frontend/Dockerfile, target: https}
    restart: unless-stopped
    user: "10001:10001"
    read_only: true
    tmpfs: [/tmp]
    ports: ["${LYRVEIL_BIND_ADDRESS:-127.0.0.1}:${LYRVEIL_HTTPS_PORT:-4243}:8443"]
    volumes:
      - {type: volume, source: lyrveil-data, target: /run/lyrveil-tls, read_only: true, volume: {subpath: lan-tls}}
    networks: [lyrveil-edge]
    depends_on:
      lyrveil-frontend: {condition: service_healthy}
    healthcheck:
      test: ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 10s

  lyrveil-backend:
    <<: *common
    container_name: lyrveil-backend
    image: lyrveil/backend:local
    build: {context: ., dockerfile: backend/Dockerfile}
    restart: unless-stopped
    user: "10001:10001"
    read_only: true
    tmpfs: [/tmp]
    env_file: [.env]
    volumes:
      - lyrveil-data:/data
      - lyrveil-models:/models:ro     # Lists and hashes files for custom profiles
    networks: [lyrveil-app, lyrveil-control, lyrveil-runtime]
    stop_grace_period: 30s
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/v1/health/live', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 900s        # Covers the backup before a migration (ADR 0102)
      start_interval: 2s

  lyrveil-orchestrator:
    <<: *common
    container_name: lyrveil-orchestrator
    image: lyrveil/orchestrator:local
    build: {context: ., dockerfile: orchestrator/Dockerfile}
    restart: unless-stopped
    user: "10001:10001"
    group_add: ["0"]           # The Docker socket is root:root, mode 660, inside containers
    read_only: true
    tmpfs: [/tmp]
    gpus: all                  # NVML only. No model runs here and no VRAM is allocated
    env_file: [.env]
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
    networks: [lyrveil-control]
    depends_on:
      lyrveil-backend: {condition: service_healthy}
    stop_grace_period: 60s
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8100/v1/health', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 15s

  lyrveil-speech:
    <<: *common
    container_name: lyrveil-speech
    image: lyrveil/speech:local
    build: {context: ., dockerfile: speech/Dockerfile, target: runtime}
    restart: unless-stopped
    user: "10001:10001"
    read_only: true
    tmpfs: [/tmp]
    cpus: 4                    # Docker refuses it on a computer with fewer processors
    mem_limit: 3g
    environment:
      LYRVEIL_LOG_LEVEL: ${LYRVEIL_LOG_LEVEL:-INFO}
    volumes:
      - lyrveil-models:/models:ro
    networks: [lyrveil-runtime]
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8200/health', timeout=2)"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 15s

  lyrveil-llm:
    <<: *common
    profiles: [ai]
    container_name: lyrveil-llm
    image: lyrveil/llm:local
    build: {context: ., dockerfile: docker/llm/Dockerfile}
    restart: "no"
    user: "10001:10001"
    gpus: all
    read_only: true
    tmpfs: [/tmp]
    environment:
      CUDA_CACHE_PATH: /var/cache/lyrveil-cuda
      CUDA_CACHE_MAXSIZE: "1073741824"
    volumes:
      - {type: volume, source: lyrveil-models, target: /models/llm, read_only: true, volume: {subpath: llm}}
      - {type: volume, source: lyrveil-data, target: /run/lyrveil, read_only: true, volume: {subpath: runtime}}
      - {type: volume, source: lyrveil-data, target: /var/cache/lyrveil-cuda, volume: {subpath: cache/cuda-llm}}
    networks: [lyrveil-runtime]
    stop_grace_period: 20s
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:5001/api/v1/model"]
      interval: 5s
      timeout: 3s
      retries: 3
      start_period: 240s
      start_interval: 2s

  lyrveil-image:
    <<: *common
    profiles: [ai]
    container_name: lyrveil-image
    image: lyrveil/image:local
    build: {context: ., dockerfile: docker/image/Dockerfile}
    restart: "no"
    user: "10001:10001"
    gpus: all
    read_only: true
    environment:
      HOME: /tmp/comfy/home
    volumes:
      - {type: volume, source: lyrveil-models, target: /opt/ComfyUI/models/checkpoints, read_only: true, volume: {subpath: image/checkpoints}}
      - {type: volume, source: lyrveil-models, target: /opt/ComfyUI/models/diffusion_models, read_only: true, volume: {subpath: image/diffusion_models}}
      - {type: volume, source: lyrveil-models, target: /opt/ComfyUI/models/text_encoders, read_only: true, volume: {subpath: image/text_encoders}}
      - {type: volume, source: lyrveil-models, target: /opt/ComfyUI/models/vae, read_only: true, volume: {subpath: image/vae}}
      - {type: volume, source: lyrveil-data, target: /run/lyrveil, read_only: true, volume: {subpath: runtime}}
      - type: tmpfs
        target: /tmp/comfy
        tmpfs: {size: 4294967296}
    networks: [lyrveil-runtime]
    stop_grace_period: 30s
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8188/system_stats', timeout=2)"]
      interval: 5s
      timeout: 3s
      retries: 3
      start_period: 180s
      start_interval: 2s

  lyrveil-downloader:
    <<: *common
    profiles: [ai]
    container_name: lyrveil-downloader
    image: lyrveil/backend:local
    restart: "no"
    user: "10001:10001"
    read_only: true
    tmpfs: [/tmp]
    entrypoint: ["python", "-m", "lyrveil.tools.models"]
    command: ["requested"]
    volumes:
      - lyrveil-models:/models
      - {type: volume, source: lyrveil-data, target: /run/lyrveil, read_only: true, volume: {subpath: downloads}}
    networks: [lyrveil-download]
    stop_grace_period: 10s

  lyrveil-models:
    <<: *common
    profiles: [tools]
    image: lyrveil/backend:local
    restart: "no"
    user: "10001:10001"
    read_only: true
    tmpfs: [/tmp]
    entrypoint: ["python", "-m", "lyrveil.tools.models"]
    volumes:
      - lyrveil-models:/models
    networks: [lyrveil-download]

networks:
  lyrveil-edge: {driver: bridge}
  lyrveil-app: {internal: true}
  lyrveil-control: {internal: true}
  lyrveil-runtime: {internal: true}
  lyrveil-download: {driver: bridge}   # Only the download tool joins it

volumes:
  lyrveil-data: {external: true}       # Created by setup.cmd, so down -v cannot remove it
  lyrveil-models: {external: true}
```

Notes:

- `depends_on` is not used for the runtimes, because the orchestrator starts them. The orchestrator depends on a healthy
  backend, so the backend has written both launch files before the orchestrator loads the text runtime
  ([ADR 0056](decisions/0056-start-the-orchestrator-and-write-the-image-launch-file.md)).
- Nothing depends on the speech service, and it depends on nothing, so no other service waits for it or fails with it.
  It mounts the whole models volume and not its folders `speech/` and `vision/`, because a volume subpath must exist
  before the container starts, and those folders exist only after the models are downloaded. It gets no `.env`, only
  `LYRVEIL_LOG_LEVEL`. It keeps nothing: `/tmp` is its only writable path.
- `lyrveil-downloader` downloads a model that the app asks for ([ADR 0107](decisions/0107-download-models-from-the-app.md)).
  It is the tool of `lyrveil-models` with the command `requested`, in a container that setup creates and only the
  orchestrator starts, as the runtimes. It needs no build of its own. It is not a runtime: it has no GPU, takes no lease
  and joins only `lyrveil-download`. Of the data volume it sees the folder `downloads/`, read-only, which must exist
  when it starts: setup creates it, and the backend too before a request.
- When a runtime needs a writable path under read-only root, P02 and P05 add a tmpfs and record it here. The text
  runtime needs only `/tmp` without a GPU (P02.1); its first model load in P02 confirms that with a GPU. The image
  runtime needs only `/tmp/comfy` in CPU mode (P05.1): its image points `HOME` and `TMPDIR` there, and `/tmp` itself
  stays read-only. Its first GPU generations (T-GPU-06, GPU.5, 2026-11-25) confirmed that with a GPU: 18 renders,
  with each catalog checkpoint, needed no other writable path.
- The text runtime has one writable folder besides `/tmp`: `cache/cuda-llm/` of the data volume, where the CUDA driver
  keeps the kernels it compiles on the first model load. With the cache in `/tmp` (its `HOME`) every load compiled
  them again, about 55 s of a 74 s load; with the folder a load takes about 17 s and the first reply after it 0.7 s
  instead of 14 s ([ADR 0067](decisions/0067-keep-the-cuda-kernel-cache-of-the-text-runtime.md)). Deleting the folder
  costs one slow load and nothing else.
- `lyrveil-https` ends TLS for the home network ([ADR 0093](decisions/0093-https-on-the-home-network.md)). Only a command
  that names the profile `https` sees it, as `start.cmd`, `stop.cmd`, `status.cmd`, `logs.cmd` and the `phone` command do.
  It mounts `lan-tls/` of the data volume read-only, and nginx reads the
  certificate only at the start, so a new certificate needs a new container. When it stops, the app on the HTTP port
  goes on.
- The volume subpaths `llm/`, `image/checkpoints/`, `image/diffusion_models/`, `image/text_encoders/`, `image/vae/`,
  `runtime/` and `cache/cuda-llm/` must exist when a runtime container starts, and `downloads/` when the downloader does. Setup creates `cache/cuda-llm/` and `downloads/` owned by 10001:10001, builds the runtime images and creates their
  containers, and the downloader's, without starting them. An installation from before ADR 0067 gets the folder and the new container with
  `setup.cmd -Rebuild`.
- `compose.test.yaml` (delivered in P01.8b) replaces the runtimes with the fakes of `tests/fakes/` and has no `gpus`
  and no Docker socket. It is a separate project, `lyrveil-test`, with its own ports (`LYRVEIL_TEST_HTTP_PORT`, default
  14200, and `LYRVEIL_TEST_HTTPS_PORT`, default 14243), volumes, image tags and settings, so it never touches
  `lyrveil-data`, `lyrveil-models` or the backup folder.
  See [Fake runtimes](testing.md#fake-runtimes).
- No service bind-mounts a Windows folder. On the reference machine a folder on `C:` was 7 to 100 times slower than a
  volume ([ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md)). Source code reaches containers only
  through image builds.
- The named container identity is verified with Compose labels. See [Security](security.md#docker-socket).

## Runtime images

### `docker/llm/Dockerfile`

Delivered in P02.1. Two stages, both on `debian:trixie-slim` pinned by digest:

1. `download`, with `curl` and `ca-certificates`: download `koboldcpp-linux-x64` from the pinned release, then stop the
   build unless its size is 628,981,944 bytes and its SHA-256 is the pin of [Technology](technology.md). The expected
   values are build arguments declared after the download, so a build with other values reuses the cached download.
2. Still in `download`: run `./koboldcpp-linux-x64 --unpack /opt/koboldcpp`, make the result readable for every user,
   and run `koboldcpp-launcher --help`, which stops the build when the unpacked launcher cannot start.
3. `runtime`, with `curl` for the health check: copy `/opt/koboldcpp` only, so the single-file binary never reaches
   the image, and `docker/llm/entrypoint.sh` as `/usr/local/bin/lyrveil-llm-entrypoint`. `HOME` is `/tmp` and the user
   is `10001:10001`.

`entrypoint.sh` reads `/run/lyrveil/llm-launch.env` as data, never with `source`. It skips blank lines and lines that
start with `#`, and requires every other line to be `KEY=VALUE`, each key of the
[launch file table](configuration.md#launch-files) exactly once with an allowed value, and `/models/llm/${MODEL_FILE}`
to be a readable file. Otherwise it prints the reason, naming the key and line but never the value, and exits 78.
Then it runs:

```bash
moe_args=()
if [ "${MOE_CPU_LAYERS}" -gt 0 ]; then
  moe_args=(--moecpu "${MOE_CPU_LAYERS}")
fi
if [ "${USE_MMAP}" = "1" ]; then
  moe_args+=(--usemmap)
fi
if [ "${SWA_PADDING}" -gt 0 ]; then
  moe_args+=(--swapadding "${SWA_PADDING}")
fi
if [ "${SMART_CACHE}" -gt 0 ]; then
  moe_args+=(--smartcache "${SMART_CACHE}")
fi
exec /opt/koboldcpp/koboldcpp-launcher \
  --model "/models/llm/${MODEL_FILE}" \
  --usecuda \
  --contextsize "${CONTEXT_SIZE}" \
  --gpulayers "${GPU_LAYERS}" \
  --batchsize "${BATCH_SIZE}" \
  --quantkv "${KV_QUANT}" \
  "${moe_args[@]}" \
  --host 0.0.0.0 \
  --port 5001 \
  --skiplauncher \
  --quiet
```

The image is the same for every text profile. Only the launch file changes.

`lyrveil-llm-entrypoint --print-command` runs the same checks, then prints that command, one argument per line, and
exits 0 without starting it. Any other argument exits 64.

`tests/docker/TextRuntime.Tests.ps1` confirms the unpacked launcher on a read-only root with only the tmpfs `/tmp`
(mounted `noexec` by default) as user 10001, with no GPU and no model: `--version` prints `1.124.2` and `--help` lists
every flag above. Whether a model load on a GPU needs any other writable path is checked by the first real load in
P02; a path it needs gets a tmpfs recorded in the Compose notes above. If the launcher needs the single-file binary
after all, the image keeps that binary, the root filesystem stays read-only and a tmpfs with exec permission holds the
extraction.

### `docker/image/Dockerfile`

Delivered in P05.1. Every stage starts from `python:3.12.16-slim-trixie`:

1. `source`, with `git`: fetch `Comfy-Org/ComfyUI` at commit `426f5eea52a7ece1dd599fff4cb6cd1f352ddd24`
   (`v0.43.0`) with `git fetch --depth 1`, stop unless `HEAD` is that commit, and remove `.git`.
2. `lock` and `lockfile`: `uv pip compile` of the commit's `requirements.txt` with `--torch-backend cu130`,
   `--only-binary :all:` and `--generate-hashes`. PyTorch packages come from `download.pytorch.org/whl/cu130`, the
   rest from PyPI. Regenerate the lock after a change of the commit, never by hand:
   `docker build -f docker/image/Dockerfile --target lockfile --output type=local,dest=docker/image .`
3. `deps`: `uv pip sync --require-hashes --only-binary :all:` of `docker/image/requirements.lock` into `/opt/venv`,
   with bytecode compiled. Then `uv pip check`, and an install of the commit's `requirements.txt` with `--no-index`,
   which fails when the lock no longer satisfies it.
4. `clip-tokens-run`, `clip-tokens` and `clip-tokens-check` (P05.3a): on top of `deps` and the source, run
   `docker/image/clip_tokens.py`, which counts the tags of the vocabulary with ComfyUI's SDXL tokenizer. `clip-tokens`
   exports the file with fresh counts, and `clip-tokens-check` fails when a stored count differs
   ([Tag vocabulary](image-generation.md#tag-vocabulary)). They are build-only stages: the runtime image never holds
   the script.
5. `runtime`: copy `/opt/venv`, `/opt/ComfyUI` and `docker/image/entrypoint.sh` as
   `/usr/local/bin/lyrveil-image-entrypoint`, compile ComfyUI's bytecode, and stop unless `torch.version.cuda` is
   13.0. `HOME` is `/tmp/comfy/home`, `TMPDIR` is `/tmp/comfy/tmp`, no bytecode is written at run time, and the user
   is `10001:10001`. The image holds no model: `models/checkpoints` has only the upstream placeholder file. The image
   measured 11.6 GB on 2026-11-07.
   Since GPU.6 the stage also creates `/tmp/comfy`, the tmpfs mount point, with mode 1777 like `/tmp`. When a mount
   point exists, the container runtime gives each new tmpfs its mode. Without it, the folder was created with 0755 at
   the first start and kept with the container, so every later start of the same container got a root-owned tmpfs:
   the entrypoint could not create its folders and exited 1, and the orchestrator reported `IMAGE_LOAD_FAILED` for
   every image job once the container had run once. T-GPU-07 found it on 2026-11-25
   ([evidence](verification/2026-11-25-gpu-mode-switches.md)).

`entrypoint.sh` reads `/run/lyrveil/image-launch.env` as data, with the same rules as the text runtime's: every
non-comment line is `KEY=VALUE`, `RESERVE_VRAM_GB` appears exactly once and `FAST_DISK` at most once, with a value of the
[launch file table](configuration.md#launch-files), and nothing else appears. Otherwise it prints the reason, naming
the key and line but never the value, and exits 78. Then it creates `output`, `input`, `temp`, `user`, `home` and
`tmp` in the tmpfs `/tmp/comfy` and runs:

```bash
exec python /opt/ComfyUI/main.py \
  --listen 0.0.0.0 --port 8188 \
  --disable-auto-launch --offline --disable-all-custom-nodes --disable-metadata \
  --preview-method none --log-stdout \
  --output-directory /tmp/comfy/output --input-directory /tmp/comfy/input \
  --temp-directory /tmp/comfy/temp --user-directory /tmp/comfy/user \
  --reserve-vram "${RESERVE_VRAM_GB}"
```

`FAST_DISK=1` appends `--fast-disk` (P27.5), which is off until it is measured. The argument `--cpu` appends ComfyUI's `--cpu`, for tests with no GPU; production never passes it.
`--print-command` runs the same checks, then prints the command, one argument per line, and exits 0 without starting
it. Any other or repeated argument exits 64.

`tests/docker/ImageRuntime.Tests.ps1` starts the image with `--cpu` on a read-only root, with only the tmpfs
`/tmp/comfy` and no network, and expects `GET /system_stats` to answer. Since GPU.6 it also starts one container twice
and expects `/tmp/comfy` to be writable, with mode 1777, at the second start. Whether a GPU generation needs any other
writable path was checked by the first real generations (T-GPU-06, GPU.5): none did. A path a later version needs
gets a tmpfs recorded in the Compose notes above.

## Data layout

```text
Volume lyrveil-data, mounted at /data in the backend
  db/lyrveil.sqlite3         Database, with -wal and -shm files
  media/                     Images, thumbnails, assets. See Image generation
  runtime/                   Launch files
  lan-tls/                   The HTTPS certificate of the home network: root.crt, which a phone installs, server.crt,
                             server.key and certificate.json. Not in the backups
  downloads/request.json     The model download that the user asked for, while it is open. Not in the backups
  backups/                   The newest 7 backups
  pre-restore-<time>/        db, media and runtime as they were before a restore, kept until you delete them
Volume lyrveil-models, mounted read-only at /models in the backend
  llm/                       Text model files, for example TheDrummer_Rocinante-X-12B-v1-Q4_K_M.gguf
  image/checkpoints/         Image checkpoints, for example NoobAI-XL-v1.1.safetensors
  image/diffusion_models/<profile>/, image/text_encoders/<profile>/, image/vae/<profile>/
                             The files of an image profile that has several
  speech/<profile>/          The files of an optional speech profile, for example supertonic-3
  vision/<profile>/          The file of the optional vision profile, wd-swinv2-tagger-v3
  .verified.json             Size, modification time and hash of each verified file
  .download.json, .lock      How far a download from the app is, and the lock of whoever changes the volume
  <file>.part                What an unfinished download left. The next download of the profile goes on from it
Windows
  <repository>\              Code, compose.yaml and .env
  %USERPROFILE%\Documents\Lyrveil\backups\   Exported backups, set by LYRVEIL_BACKUP_DIR; the newest 14
```

## Backup and restore

| Action | Command | Content |
| --- | --- | --- |
| Backup | `.\scripts\lyrveil.cmd backup`, or **Impostazioni > Dati** | Consistent database copy through the SQLite backup API, media and launch files |
| List | `dir $env:USERPROFILE\Documents\Lyrveil\backups` | |
| Restore | `.\scripts\lyrveil.cmd restore <file>` | Replaces data after checking the manifest |
| Export character | Character profile | [JSON format](character-system.md#exchange-format) |
| Download a chat | **Scarica la chat** in the chat's menu, or every chat in **Impostazioni > Dati** | [Markdown for reading](#downloading-a-chat) |

A backup is `lyrveil-<UTC time>.tar` with `manifest.json` (schema revision, app version, SHA-256 of each file). It
includes private content and is not encrypted, so store it accordingly.

The backend makes one backup a day at its first idle moment, and one before a new version changes the database (below).
It keeps the newest 7 in the volume. `start.cmd`, `stop.cmd` and the backup command copy the backups that are missing
from the Windows backup folder, which keeps the newest 14 (`LYRVEIL_BACKUP_KEEP`). Resetting Docker Desktop's data or
uninstalling it deletes the volumes, so the Windows folder is what limits the loss to one day.

Since [ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md) deleting a chat or a character leaves no copy
in the backups either. The deletion writes `backups/erased-at` in the volume, the UTC time it committed. A backup
written at or before that time is stale: the daily backup is due again at once and writes a new one at the next idle
moment, then deletes every stale backup of the volume; `export-backups`, which `start.cmd`, `stop.cmd` and the backup
command run, deletes the stale copies of the Windows folder after its copy. Neither deletes a stale backup until a
newer one exists in the same folder, so there is always a backup to restore. A backup copied elsewhere by hand is
outside Lyrveil's reach.

Restore steps:

1. Verify the manifest in a container with no network and the file's folder mounted read-only. Refuse a schema newer
   than the installed app.
2. Run `stop.cmd`. Here it deletes no copy from the Windows backup folder.
3. Move `db` and `media` in the data volume to `pre-restore-<time>/`.
4. Extract and verify hashes.
5. Run `start.cmd`, which applies any pending migrations.

An older-schema backup migrates forward at start.

Before a migration ([ADR 0102](decisions/0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md), P25.18,
`backend/src/lyrveil/services/migration_backup.py`): when the database is at an older revision, the backend writes a
backup before it changes it, with the same code and behind the same lock as the others. A new, empty or current database
gets none. When the newest backup already holds the same files and passes its check, it is kept and no other is written,
so a start that fails again and again adds one backup. When the backup cannot be written, or the database comes from a
newer version, nothing is changed: the backend logs `migration_refused`, says on standard error what to do and stops
with status 69, and `start.cmd` shows it and exits 3. To go back to the version before an update, check out and rebuild
that version, then restore the backup written before the migration: the older version refuses the migrated database.

Delivered in P01.6d, in `scripts/lib/DataFiles.psm1` and `backend/src/lyrveil/cli.py` (since P22.7 the archive itself is
`backend/src/lyrveil/services/backup_archive.py`)
([evidence](verification/2026-11-07-data-files.md)): the `backup` and `restore` commands and the `cli.py` commands
`backup`, `export-backups`, `restore-check` and `restore`. Every container runs the local backend image with
`--network none --read-only --cap-drop ALL` as `10001:10001`. Delivered in P03.7b: the daily backup and the pruning to
7 in the volume (`backend/src/lyrveil/services/daily_backup.py`), the copy at start and stop (`Copy-BackupToWindows` in
`scripts/lib/ToolContainer.psm1`), and the T-DCK-12 round trip in `tests/docker/Data.Tests.ps1`. Delivered in P22.7:
**Impostazioni > Dati** ([ADR 0089](decisions/0089-backups-from-the-data-page.md)). Delivered in P25.18: the backup
before a migration and the limit of the Windows folder.

- **Impostazioni > Dati** lists the backups of the volume and makes one now, through `POST` and `GET /backups`. The
  running backend writes it with the same code as the daily backup and behind the same lock
  (`backend/src/lyrveil/services/backups.py`), so only one is written at a time, and it counts as the backup of the day.
  It stays in the volume until `start.cmd`, `stop.cmd` or the backup command copies it to the Windows folder. The page
  shows the restore command as text and offers no restore, download or deletion.

- The daily backup runs inside the backend and writes the same archive as `backup`. Every 60 s it checks whether a
  backup is due: none in `backups/` was written on the current day in `LYRVEIL_TZ`, a backup of the command included.
  It then writes one only while idle: no generation job is `running`, and SQLite's `PRAGMA data_version` on a
  read-only connection is unchanged since the previous check, so nothing committed a write for at least 60 s. A backup
  taken during writes is still consistent, because the SQLite backup API copies one snapshot; a media file that changes
  during the copy fails the archive's check, and nothing is kept. After a failure, such as a full volume, the next try
  waits one hour. A backup cut by a stop leaves `.lyrveil-*` entries in `backups/`, which the backend removes at its next
  start, after which **Dati** says that the last backup failed. Then the oldest backups beyond the newest 7 are deleted
  from the volume; `backup` prunes the same way.

- The backup folder is `LYRVEIL_BACKUP_DIR` from `.env`, with `%VARIABLES%` expanded, or
  `%USERPROFILE%\Documents\Lyrveil\backups` when it is empty. A value that is not an absolute folder on a drive, or
  holds a comma or a double quote, exits 1. The folder is created when missing.
- `LYRVEIL_BACKUP_KEEP` in `.env` is how many copies the folder keeps: 14 when it is empty, every copy with `0`. Another
  value that is not a whole number up to 9999 exits 1. The older copies are deleted after a new one was copied, never
  while no new one comes, and each is named in the output. Only files named `lyrveil-<UTC time>.tar` count, so a renamed
  copy stays. Nothing is deleted when none of the copies that would stay passes `restore-check`: the command says so in a
  `WARNING` line, and the copy itself succeeded. The stop of a `restore` runs `export-backups` with `--copy-only`, which
  deletes nothing: the backup to restore can be the oldest copy, or one from before a definitive deletion.
- `backup` takes no argument. Docker not running, a missing or unlabelled data volume and a missing backend image
  exit 2. `python -m lyrveil.cli backup`, with only the data volume mounted, copies `db/lyrveil.sqlite3` with the SQLite
  backup API, so the backend may keep running, and adds every file of `media/`, except `media/.staging`, and of
  `runtime/`. It writes `backups/lyrveil-<UTC time>.tar` under a temporary name, runs the same check as
  `restore-check` on it, and only then gives it its name. A database that does not exist yet, or has no Alembic
  revision, exits 1. `python -m lyrveil.cli export-backups` then copies, with the data volume read-only and the
  Windows folder as its only writable mount, every `lyrveil-*.tar` that the folder lacks by name and that is new enough
  to stay, through a `.part` file. Nothing in the folder is overwritten.
- `manifest.json`, the first member, holds `format` (`lyrveil-backup`), `format_version` 1, `created_at`,
  `app_version`, `schema_revision` (the Alembic revision of the copied database) and, for each file, `path`, `bytes`
  and `sha256`.
- `restore <file>` takes exactly one file. Step 1 is `python -m lyrveil.cli restore-check` with only the file's folder
  mounted, read-only. It refuses, with exit status 1 and without stopping anything, a file that is not an uncompressed
  tar, a missing or invalid manifest, an entry the manifest does not list or one that is not a regular file, a path
  outside `db/lyrveil.sqlite3`, `media/` and `runtime/`, a size or SHA-256 that differs, and a schema revision that the
  installed migrations do not know, which means a newer app. Then the command asks; no answer exits 5. Step 2 runs
  `stop.cmd`. Steps 3 and 4 are one `python -m lyrveil.cli restore`: it checks again, extracts to `.restore-<time>/`
  in the data volume with every hash checked once more, then moves `db`, `media` and `runtime` to
  `pre-restore-<time>/` and the extracted ones into place with renames. A failed rename puts everything back, and any
  failure exits 1 with Lyrveil stopped. `backups/` and every other folder stay. Step 5 runs `start.cmd` and returns its
  status.

### Downloading a chat

**Scarica la chat**, in the menu of a chat (P25.16), saves it as a Markdown file: the title, who is in it, a heading for
each day in `LYRVEIL_TZ`, and every finished message with its author, by name also in a group, and its time. A photo is
the word *Foto* with its caption under it, and a voice message is *Messaggio vocale* with its length and its transcript,
if it has one: the sound is not in the file. The file holds what the chat shows: no deleted message, no other version of
a reply, no failed one, no memory, prompt or photo. Its headings are in the language of the interface. Nothing reads it
back, so it is not a backup. **Impostazioni > Dati** saves every chat in one file, archived ones included, by character.

- The backend writes the file while it sends it (`services/chat_export.py` and `services/chat_markdown.py`) and keeps no
  copy. An error in the middle ends the download, and the browser saves nothing.
- The file is not encrypted, and the application says so before the download. Deleting a chat later does not reach a
  file that was saved.
- Every chat at once can only be downloaded on the computer that runs Lyrveil. A paired phone gets one chat at a time,
  because [ADR 0089](decisions/0089-backups-from-the-data-page.md) gives no phone a file with everything in it.
- Tests: T-MSG-22.

## Upgrade

```powershell
.\scripts\lyrveil.cmd backup
git pull
.\setup.cmd -Rebuild
.\restart.cmd
```

An installation from before the speech service gets its image with this `setup.cmd`. Without it, `start.cmd` starts
everything else and prints a warning. One from before the downloads of the app gets the container `lyrveil-downloader`
with `setup.cmd` too, and `start.cmd` runs setup by itself when that container is missing.

Data is preserved, and the backend makes a backup by itself before it changes the database. The first start can then take
some minutes with many photos. Runtime upgrades change pinned versions in the repository and go through the GPU tests
first.

## Uninstall

Stop services, remove containers and images. Data stays until you delete it yourself.

```powershell
.\stop.cmd
docker compose --profile ai --profile tools --profile https down --rmi local
```

The volumes `lyrveil-data` and `lyrveil-models` hold your conversations, images and weights, and they stay. Remove them
only on purpose with `docker volume rm lyrveil-data lyrveil-models`. Deleting them is permanent. Exported backups stay in
the Windows folder.

## Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| A container script fails with `bad interpreter: ^M` | Git converted line endings despite `.gitattributes` | Clone again with `git clone -c core.autocrlf=false` |
| "Running scripts is disabled on this system" | A `.ps1` file was started directly | Use the `.cmd` files, which bypass the policy for their own process only |
| `could not select device driver "nvidia"` | Docker Desktop has no GPU support | Update Windows driver and WSL with `wsl --update`, and use the WSL2 backend |
| `nvidia-container-cli : initialization error` | Docker daemon state | Restart Docker Desktop |
| Preflight: memory too low | `.wslconfig` absent or too small | Apply [WSL2 memory](#wsl2-memory) |
| Preflight: volume missing | Volumes removed, or Docker Desktop's data was reset | `.\setup.cmd`, then restore the newest backup from the Windows folder |
| Start stops with `migration_refused` | No backup could be made before an update of the database, often for lack of space, or the database comes from a newer version | Follow the message above it in the log. Nothing was changed |
| Port 4200 in use | Another program | Set `LYRVEIL_HTTP_PORT` and restart |
| `WARNING  HTTPS for phones` at the start | No good certificate, an image that was never built, or port 4243 in use | Run `.\scripts\lyrveil.cmd phone`. If the port is in use, set another `LYRVEIL_HTTPS_PORT` first |
| Model size or hash mismatch | Interrupted or changed file | `.\scripts\lyrveil.cmd models -Verify` names it and prints the command that downloads it again |
| "Altri programmi stanno usando la scheda video" | Games, browsers, video tools | Close them. Lyrveil retries by itself |
| Replies are slow | Partial GPU offload, low free VRAM | **Risorse AI** shows free VRAM and speed. Close GPU programs |
| Level B or C in use | Earlier out-of-memory | Free VRAM, then return to level A in **Impostazioni > Modelli AI** |
| `MODEL_FILE_MISSING`, or a picture that says its model is not ready | The active profile's file was not downloaded or was moved. The realistic image model comes only on request | **Scarica** in **Impostazioni > Modelli AI**, or `.\scripts\lyrveil.cmd models -Model <id>`, or choose another profile |
| State `ERROR` | Repeated failures | **Riprova** in **Risorse AI**, then `.\logs.cmd lyrveil-orchestrator` |
| `RUNTIME_CONTAINER_MISSING` | Runtime containers removed | `.\setup.cmd` |
| `WARNING  lyrveil-speech: not started` | Its image is missing, or Docker refused the container, for example with fewer than 4 processors | Everything else works. Run `.\setup.cmd` to build the image, then `.\start.cmd` |
| Black or broken image | VAE or model file problem | Regenerate. If it repeats, check the files with `.\scripts\lyrveil.cmd models -Verify` |
| Images look wrong for a character | Identity slots empty or too generic | Fill the slots in **Aspetto**, lock the right ones, then regenerate |
| Character answers in English | Language setting or weak examples | Check the conversation language and add Italian example exchanges |
| Character uses the wrong gender or address form | Field left on **Non indicato**, or a profile without **Qualità verificata** | Set the gender and *tu* or *Lei* on the card, and your own gender in **Impostazioni > Generali** |
| Time looks wrong in messages | Time zone | Set `LYRVEIL_TZ` and restart |
| Disk grows | Images, backups and Docker's disk image | Lower `LYRVEIL_BACKUP_KEEP`. Review the gallery. Remove unused models with `.\scripts\lyrveil.cmd models -Remove <id>` |
