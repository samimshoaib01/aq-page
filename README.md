# AQ Overlay

AQ Overlay shows text from a browser in a floating window on a Mac or Windows PC. The sender and receiver connect automatically. Anyone who can reach the service can send and receive messages.

## Run on a Mac

Unzip the download for your Mac, drag **AQ Overlay** into **Applications**, and open it. The green menu-bar icon lets you show, hide, reposition, or quit the overlay. The `⌘⇧Space` keyboard shortcut works after macOS grants the app Accessibility permission. The app is ad hoc signed. macOS may ask you to approve it on first launch because it has no Apple notarization.

Open [AQ Overlay Sender](https://aq.shoaib.com.np) in a browser and wait for **1 overlay connected**. Type a message and click **Send**. **Clear overlay** removes the current message.

## Run from source

Use Python 3.13 and run the commands from the project folder.

**macOS**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r overlay/requirements-macos.txt
.venv/bin/python overlay/macos.py
```

**Windows**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r overlay\requirements-windows.txt
.\.venv\Scripts\python.exe overlay\windows.py
```

Use **Ctrl+Shift+Space** to show or hide the Windows overlay.

## Hosting

Render deploys the free `aq-overlay` web service from the [AQ overlay branch](https://github.com/samimshoaib01/aq-page/tree/aq-overlay). The same service hosts the browser sender and WebSocket relay. Cloudflare handles public HTTPS and forwards traffic to Render through the Worker in `cloudflare/worker.js`.

The relay keeps the current message in memory until cleared or the service restarts. A free Render service may take time to wake up after inactivity.

## Run locally

```sh
python -m pip install -r requirements.txt
python server.py
```

Open `http://localhost:8765`. To connect a receiver locally, set `AQ_SERVER_URI=ws://localhost:8765` before launching it.
