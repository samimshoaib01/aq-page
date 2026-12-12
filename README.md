# AQ Overlay

AQ Overlay sends text from a browser to a floating window on a Mac or Windows PC. The Render web service serves both the sender page and the WebSocket relay. The receiver runs on your friend's computer. The AQ service has its own shared access key and current message.

## Use AQ

1. Find the generated `AQ_ACCESS_KEY` on the [AQ service Environment page](https://dashboard.render.com/web/srv-dcecigt9el5s73a98lo0/env). Share it privately with the people using AQ.
2. Have your friend start the desktop receiver using the commands below and enter the key.
3. Open [the AQ sender](https://aq.shoaib.com.np), enter the same key, and wait for the sender to show that an overlay is connected. Type a message and click **Send**. **Clear overlay** removes the current message.

## Hosting

Render deploys the free `aq-overlay` web service from the [AQ overlay branch](https://github.com/samimshoaib01/aq-page/tree/aq-overlay). The Blueprint generates the AQ access key. The browser sender and relay share one service.

Cloudflare terminates TLS for `aq.shoaib.com.np`. Its proxied CNAME points to `aq-overlay.onrender.com` with Auto TTL. The `aq-overlay-proxy` Worker runs on `aq.shoaib.com.np/*` and forwards HTTPS requests and WebSocket upgrades to the Render hostname. The Worker source is in `cloudflare/worker.js`. The route lets AQ use the existing Cloudflare zone within Render's custom domain allowance.

Free services may take time to wake up after inactivity. The relay keeps the current message in memory until cleared or the service restarts.

## Start the desktop receiver

Use Python 3.13. Run the commands from the project folder. The receiver prompts for the same AQ access key as the browser.

**macOS**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r overlay/requirements-macos.txt
.venv/bin/python overlay/macos.py
```

Use **⌘⇧Space** or the AQ menu bar icon to show or hide the overlay. If global shortcuts are blocked, grant the terminal app the macOS Accessibility permission it prompts for, then restart the receiver.

**Windows**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r overlay\requirements-windows.txt
.\.venv\Scripts\python.exe overlay\windows.py
```

Use **Ctrl+Shift+Space** to show or hide the overlay.

## Run locally

In a Python environment with `requirements.txt` installed, start the relay with a disposable local key.

```sh
python -m pip install -r requirements.txt
AQ_ACCESS_KEY=local-test-only python server.py
```

Open `http://localhost:8765` and enter `local-test-only`. To connect a desktop receiver locally, set `AQ_SERVER_URI=ws://localhost:8765` before launching it and enter the same test key.
