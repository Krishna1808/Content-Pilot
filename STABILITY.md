# Running a Content Pilot workspace

## Review and costs

All five posters and both reels need approval for ZIP export. Watch reels in full. Frame sampling checks exposure, motion and decoding, and cannot judge whether food, captions or narration are accurate. For older campaigns use **Costs & exports > Revalidate files**. This can call review providers. Editing approved media invalidates approval. Rejected posters and review reasons inform future briefs. Creative scores are advisory and have no measured link to sales or engagement.

A single API process runs two campaign workers. Pause and cancel take effect at checkpoints. Pending requests may finish, and a paused job holds a slot. Restart interrupted stages from the dashboard. Regeneration can consume credits. Upload additional photos and silent-source MP4 footage in the brand kit to vary product shots. Reels otherwise animate stills.

The optional backend setting PILOT_RATES_INR maps exact service labels to operator-supplied rates. Example with illustrative values only

    PILOT_RATES_INR='{"Groq text":{"input_million":1,"output_million":2},"Cloudflare images":{"per_call":0.02}}'

Estimates count successful calls with sufficient usage data. Unpriced providers are excluded. Check invoices for actual charges.

## Backup and recovery

The running API checks every 15 minutes for a daily backup when no campaign job is active. It keeps seven UTC dates under backend/backups/content-pilot-daily. Set PILOT_BACKUPS to a dedicated external directory for off-machine protection. Archives contain private campaign data and are unencrypted. Protect access and storage. Purging a campaign leaves older backups intact.

Run from backend with the virtual environment active. Stop writes for a consistent manual recovery point. A forced backup replaces today's archive.

    python -m services.recovery backup
    python -m services.recovery restore path/to/archive.zip new-staging-directory

Restore verifies the ZIP and SQLite integrity in a new directory. Inspect the staged memory and outputs folders. With the API stopped, preserve the original folders and switch both together. Retain the config, credentials and code version separately. Browser-only profiles must be saved in the new dashboard to enter the database.

## Hosted configuration

Local mode assumes a trusted computer. Bind both processes to loopback only. For hosting use one dedicated deployment per business, with separate credentials, volumes and a dedicated host or network address. Profiles inside a deployment share one login and access to all campaigns. There are no per-user permissions.

Set provider settings in backend/.env. In the project root supply PILOT_DOMAIN (hostname), PILOT_LOGIN, PILOT_HASH (Caddy bcrypt password hash in single quotes), and PILOT_PROXY_SECRET (independent random secret) through the environment or ignored .env. Point DNS to the gateway and allow ports 80 and 443. Keep the API and web services private.

    docker compose config -q
    docker compose up --build -d

Verify authentication, HTTPS, backups and a staged restore before onboarding. New volumes start empty. The default backup volume is on the same host. Never share the SQLite file between API processes. This deployment does not include managed cloud storage or distributed workers.
