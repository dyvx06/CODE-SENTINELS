# CodeSentinel AI

Scans Python and JavaScript code, explains what it finds, suggests fixes and tests them in an isolated
container. It runs entirely on your own computer. Submitted code is not sent anywhere.

## Set up (Windows)

You need an up-to-date Windows 10 or 11 with 16 GB of memory, and
[Docker Desktop](https://www.docker.com/products/docker-desktop/). Everything else runs inside Docker.
The first start downloads about 8 GB.

1. Install Docker Desktop, restart the computer if it asks, and open it. Wait until it says it is running.
   If it asks to install or update WSL, agree: Docker needs that part of Windows.
2. Put `CodeSentinel-AI.zip` in the Downloads folder.
3. Open PowerShell and run these one at a time:

```powershell
cd $HOME\Downloads
```

```powershell
tar -xf CodeSentinel-AI.zip
```

```powershell
cd CodeSentinel-AI
```

```powershell
docker compose up -d
```

If a download stops with an error, run the last command again.

Open http://localhost:8000 and create an account. Accounts exist only in the database on your computer.
Scans work at once. The AI starts working when its model has finished downloading in the background: the top bar
then says "AI ready". To see how far the download is, run `docker compose logs --tail 1 model`.

## Start and stop

Open Docker Desktop, then run these in PowerShell:

```powershell
cd $HOME\Downloads\CodeSentinel-AI
```

```powershell
docker compose up -d
```

Stop the app with `docker compose stop`. Your accounts and scans are kept.

## How it works

| Step | What runs |
|---|---|
| Submit | Paste, upload, or pick a file from a public GitHub repository |
| Analyze | Pylint, Bandit, Semgrep (our rules in `backend/rules/custom.yml` plus its public packs), Tree-sitter |
| Explain | A local model through Ollama, which also looks for bugs the scanners missed |
| Improve | The model rewrites the affected function. The result must parse, and the scanners run on it again |
| Validate | pytest runs your approved tests on both versions in a container with no network and a 10 second limit |

The full project document is [CodeSentinel-AI-Project-Documentation.pdf](CodeSentinel-AI-Project-Documentation.pdf).
The design and its limits are in [docs/design.md](docs/design.md).

## Change the code

All the source code is here: the server in `backend`, the web page in `frontend` and the test container in
`sandbox`. After a change, build and start it again:

```powershell
docker compose up -d --build
```

`setup.sh` and `run.sh` are for running it on Linux without `compose.yaml`. They are not needed on Windows.

## Settings

`OLLAMA_MODEL` chooses another Ollama model. The default is `qwen3.5:4b`. For example, a smaller one for a computer
with 8 GB of memory:

```powershell
$env:OLLAMA_MODEL = "qwen3.5:2b"; docker compose up -d
```

## Tests

```powershell
docker compose exec app pytest -n 2
```

The tests use the real scanners and real containers, a temporary database, and a stand-in for the AI model.
If memory is short, unload the model first with
`docker compose exec ollama ollama stop qwen3.5:4b`, or they run several times slower.
