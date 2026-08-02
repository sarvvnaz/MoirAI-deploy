# Deploy MoirAI on Chabokan

This package serves Flutter Web, FastAPI, SQLite, and generated reminder images
from one Docker service and one domain.

## 1. Put the project in GitHub

Commit the contents of this folder to your repository. Do not commit a real
`.env`, the SQLite database, or generated reminder images.

## 2. Create the Chabokan Docker service

Choose deployment from Git and point Chabokan at the repository and the
root-level `Dockerfile`.

Set the service's default internal port to `8000` (TCP). The container already
starts one Uvicorn worker, which is the correct choice for this small SQLite
experiment.

## 3. Add environment variables

In the Chabokan service settings, add the variables from
`Backend/.env.example`. Replace these three values with real, private values:

- `SECRET_KEY`
- `ADMIN_EXPORT_KEY`
- `AVALAI_API_KEY`

Keep `ENVIRONMENT=production`, `DATA_DIR=/data`, and `PORT=8000`.

Generate safe random values for the two secrets on your Mac:

```bash
openssl rand -hex 32
```

Run it twice and use a different value for each secret.

## 4. Add the persistent disk before the experiment

In the Docker service dashboard, open **Disks**, create a disk, and set its
destination inside the container to:

```text
/data
```

This one directory contains both:

```text
/data/app.db
/data/reminders/
```

Without this disk, participant data and generated images can disappear after
a redeploy or container replacement.

## 5. Deploy and verify

After the build finishes, open:

```text
https://YOUR-CHABOKAN-DOMAIN/health
```

Expected response:

```json
{"status":"ok"}
```

Then open the domain root. The Flutter signup screen should load. Create one
test participant and confirm that the browser's Network panel sends API calls
to the same Chabokan domain, not `127.0.0.1`.

The bundled Chrome extension accepts Chabokan HTTPS subdomains and learns the
exact API origin when the participant connects. If you later attach a custom
domain outside `*.chabokan.net`, add that domain to `externally_connectable` in
the extension manifest and rebuild `Backend/app/static/moirai-extension.zip`.

## Local production-style test

If Docker is installed:

```bash
docker build -t moirai .
docker run --rm -p 8000:8000 \
  -e SECRET_KEY=local-test-secret \
  -e ADMIN_EXPORT_KEY=local-export-secret \
  -e AVALAI_API_KEY=YOUR_TEST_KEY \
  -v moirai-data:/data \
  moirai
```

Then open `http://127.0.0.1:8000`.

## Important security note

The uploaded source contained API/auth values in local environment files.
Those files are intentionally excluded from this package. If any key was ever
committed to GitHub or shared publicly, rotate it before the participant test.
