# AQ Overlay

AQ Overlay sends text from a browser to a floating window on a Mac or Windows PC. The Render web service serves both the sender page and the WebSocket relay. The receiver runs on your friend's computer. The AQ service has its own shared access key and current message.

## Deploy to Render

1. Use the [AQ overlay branch](https://github.com/samimshoaib01/aq-page/tree/aq-overlay) of the AQ repository.
2. In [Render](https://dashboard.render.com/), create a Blueprint from that repository. The included `render.yaml` declares a Free web service, registers `aq.shoaib.com.np`, and generates `AQ_ACCESS_KEY`. Retrieve the key from the new service's Environment tab and share it privately with the people using AQ.
3. In the Cloudflare `shoaib.com.np` zone, go to **DNS → Records → Add record** and enter the values below.
4. In Render, return to the new service's **Settings → Custom Domains** and verify the domain. Once Render issues the TLS certificate, open [the AQ sender](https://aq.shoaib.com.np), enter the key, launch the receiver, and send a test message. The sender shows how many receivers are connected.

| Cloudflare field | Value |
| --- | --- |
| Type | CNAME |
| Name | `aq` |
| Target | The new service's exact `.onrender.com` hostname shown by Render |
| Proxy status | DNS only |
| TTL | Auto |

[Render custom domain setup](https://render.com/docs/custom-domains) · [Render's Cloudflare instructions](https://render.com/docs/configure-cloudflare-dns)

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
