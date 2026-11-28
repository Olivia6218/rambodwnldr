# rambodwnldr — self-hosted video downloader

Your own downloader. The page, the backend and the downloads all run on
YOUR server — nothing goes through any third-party downloader site.

## Files

- `index.html` — the page (frontend)
- `app.py` — the backend (Flask + yt-dlp). Serves the page and does the downloads
- `requirements.txt` — Python packages

## Easiest free option: Render (no credit card)

Not a VPS, but it runs this exact backend for free, forever, with no
card — and it gives you HTTPS, which the split-hosting setup needs.

1. Put these files in a GitHub repo (the `Dockerfile` included).
2. On render.com: **New → Web Service → Build from a Git repository**,
   pick the repo, choose the **Free** instance type, deploy.
3. Your backend address will be like `https://rambodwnldr.onrender.com`.
   Put that in `index.html` (`const API = "..."`) and upload the page to
   InfinityFree as described in the split-hosting section below.
4. Catches: the free service sleeps after 15 idle minutes (first visit
   takes ~1 minute to wake it), and YouTube may still bot-check Render's
   IPs — if downloads fail with a sign-in error, add your `cookies.txt`
   in Render under **Environment → Secret Files** (filename
   `cookies.txt`); the backend finds it automatically.

## Quick start (Ubuntu VPS)

```bash
# 1. System packages
sudo apt update && sudo apt install -y python3 python3-venv ffmpeg

# 2. Put these files in a folder, e.g. /opt/rambodwnldr, then:
cd /opt/rambodwnldr
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3. Test run
python app.py
# Open http://YOUR_VPS_IP:5000 in a browser
```

## Split hosting (page on InfinityFree + backend on a VPS)

InfinityFree can only host static pages, so put just the page there and
run the backend on your VPS:

1. Set up the backend on the VPS (Quick start / production below) and
   make sure it answers, e.g. `http://YOUR_VPS_IP:5000`.
2. In `index.html`, near the top of the script, set your backend address:
   `const API = "https://api.yourdomain.com";` (no trailing slash).
   The backend already sends the CORS headers browsers require for this.
3. Upload ONLY `index.html` to InfinityFree (into the `htdocs` folder,
   via their file manager or FTP).
4. IMPORTANT — HTTPS rule: if the InfinityFree page is opened over
   **https**, the backend must be **https** too, or the browser blocks
   the calls as "mixed content". Either put the backend behind nginx +
   certbot (below) with its own domain/subdomain, or open the page via
   plain http.

## Run it properly (production)

Use gunicorn + systemd so it stays up and restarts on reboot.

`/etc/systemd/system/rambodwnldr.service`:

```ini
[Unit]
Description=rambodwnldr
After=network.target

[Service]
WorkingDirectory=/opt/rambodwnldr
ExecStart=/opt/rambodwnldr/venv/bin/gunicorn -w 2 --timeout 600 -b 127.0.0.1:5000 app:app
Restart=always
User=root

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now rambodwnldr
```

Then put nginx in front (and point your domain at the VPS):

```nginx
server {
    listen 80;
    server_name yourdomain.com;
    client_max_body_size 20m;
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_read_timeout 600s;
    }
}
```

Add free HTTPS with: `sudo apt install certbot python3-certbot-nginx && sudo certbot --nginx`

## If YouTube says "Sign in to confirm you're not a bot"

YouTube often blocks datacenter IPs. Fix: give yt-dlp your browser cookies.

1. In your own browser (logged into YouTube), install a "Get cookies.txt"
   style extension and export cookies for youtube.com.
2. Save the file as `cookies.txt` in the same folder as `app.py`.
3. Restart the service: `sudo systemctl restart rambodwnldr`

The backend picks up `cookies.txt` automatically when it exists.

## Keep it working

YouTube changes things often — when downloads start failing, update yt-dlp:

```bash
cd /opt/rambodwnldr && source venv/bin/activate && pip install -U yt-dlp
sudo systemctl restart rambodwnldr
```

## Notes

- Downloads are fetched by your server and streamed to the visitor, so
  your VPS bandwidth is what matters. Big 4K files = big bandwidth.
- Only download content you own or have permission to save.
