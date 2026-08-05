
## 1. Create/obtain a normal valid Fuse access token

Create/obtain a normal valid Fuse access token and add it to:

`/home/asingh/2026x_visualizer_agentic_07_15_2026/src/hdlclient/python-chat-demon/.env`

```env
FUSE_API_URL=https://orw-edai.wv.mentorg.com/model-manager/api/v1/
FUSE_APP_KEY=<current Fuse access token>
```

## 2. Run the application registration notebook

Open and and run `create_fuse_app_credentials.ipynb`, I have placed at `/home/asingh/2026x_visualizer_agentic_07_15_2026/src/hdlclient/python-chat-demon`

You can upload and run this notebook at https://orw-edai.wv.mentorg.com/notebook/

It creates a Fuse application and prints:

```env
FUSE_CLIENT_ID=<registered app id>
FUSE_CLIENT_SECRET=<registered app key>
```

## 3. Add the registered application credentials

Add only those two resulting entries to the local `.env`:

```env
FUSE_CLIENT_ID=<registered app id>
FUSE_CLIENT_SECRET=<registered app key>
```

The app key is valid for three years. Keep it private.

## 4. Create a maximum-lifetime PAT

Create a maximum-lifetime PAT:

```bash
cd /home/asingh/2026x_visualizer_agentic_07_15_2026/src/hdlclient/python-chat-demon;
.venv/bin/python ask_fuse_agent.py --create-pat --pat-lifetime-days 180
```

This writes `.fuse_pat.json` with owner-only permissions and reports:

```text
expires in 15552000 seconds
```

## 5. Start the agent normally

```bash
.venv/bin/python ask_fuse_agent.py
```

It automatically reads `.fuse_pat.json` first and uses the long-lived PAT. Re-run step 4 before the 180-day PAT expires, or if it is revoked.
