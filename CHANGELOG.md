# Changelog

## 0.4.1

- `GET /v1/printers/{id}/cover` returns the rendered picture of the current job, from `image.cola_cover_image`. `"cover_entity"` in `ha_printers_json` overrides it. No option has to change.

## 0.4.0

- `GET /v1/printers/{id}/snapshot` returns a still picture from the printer's camera. It is 503 when the camera gives none.
- The camera is found from `status_entity` (`sensor.cola_print_status` reads `camera.cola_camera`). `"camera_entity"` in `ha_printers_json` overrides it. No option has to change.
- On a P2S, turn on **LAN Only Liveview** on the printer's screen first. LAN Only mode itself stays off.

### Live video

- `POST /v1/printers/{id}/live` gives a one-time ticket for the WebSocket `/v1/live`. The browser gets WebSocket video at once and moves to a direct WebRTC connection when its network allows one.
- go2rtc 1.11.0 is in the image and is reached only inside the add-on.
- New options: `live_sources_json` (empty means no live video) and `live_websocket_fallback`. Existing options are unchanged.
- At most 3 viewers. A WebSocket session ends after 10 minutes.

## 0.3.1

- `remaining_min` is right when Home Assistant reports the remaining time in hours. It was read as minutes, so three hours showed as 3.

## 0.3.0

- `/v1/printers` adds `telemetry`: nozzle, bed and chamber temperatures, layers, speed profile, AMS filament and the external spool.
- The sensors are found from `status_entity` (`sensor.cola_print_status` reads `sensor.cola_*`), so no option has to change. `"ams_prefix"` or `"telemetry_prefix"` in `ha_printers_json` override what is found.
- Values that Home Assistant does not have are null. Nothing else changes.

## 0.2.0

- `POST /v1/html-to-pdf` converts HTML to PDF through the internal Gotenberg add-on. Authenticate with `pdf_render_secret`, not `ha_api_key`.
- `/health` includes `pdf.ready` and `pdf.engine`.
- Swagger tags: health, printers, pdf, cups.
- Additive options: `pdf_render_secret`, `gotenberg_url`. Existing keys are unchanged. Update the add-on; do not reinstall.
- Chromium runs in the **Oneto3D Gotenberg** add-on from the `oneto3d-ha-pdf-api` repository. Do not Cloudflare-tunnel port 3000.

## 0.1.5

- `POST /v1/document-prints` submits packing-slip and shipping-label PDFs to allowed CUPS queues.
