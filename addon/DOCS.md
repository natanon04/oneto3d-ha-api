# Oneto3D HA Tracking API

เพิ่ม Git URL `https://github.com/natanon04/oneto3d-ha-api.git` ใน **Settings → Add-ons → Add-on Store → ⋮ → Repositories** แล้วติดตั้ง **Oneto3D HA Tracking API**

ตั้ง `ha_api_key` เป็นคีย์สุ่มที่ใช้ร่วมกับแอดมิน และตั้ง `ha_printers_json` เป็น JSON array ของเครื่องและ entity IDs ตาม `.env.example` จากนั้นเริ่ม add-on. ถ้าต้องการ Tag อัตโนมัติ ให้ตั้ง `ha_webhook_url` เป็น `https://admin.oneto3d.com/api/webhooks/ha-printer` และตั้ง `ha_webhook_secret` ให้ตรงกับ `HA_WEBHOOK_SECRET` ของแอดมิน — add-on จะยิง webhook เมื่อสถานะหรือ `task_name` เปลี่ยน (ไม่ใช่ cron ของ admin). **Cron** `ha-sync` บน admin (`/api/cron/ha-sync`) ตั้งแยกที่ **Plesk Scheduled Tasks** ด้วย `CRON_SECRET`; รายละเอียดใน `oneto3d_webapp/docs/PRINT_AUTO_TAG_DEPLOY.md`. ค่าเริ่มต้นใช้ Supervisor API และ token ที่ Supervisor จัดให้.

เปิด `ha_enable_docs` เพื่อใช้ Swagger ที่ `https://ha-api.oneto3d.com/docs` (Cloudflare Tunnel ชี้พอร์ต **8010** เท่านั้น)

## อัปเดตรุ่นโดยไม่ให้ค่าตั้งหาย

กด **Update** ในหน้า add-on ห้าม Uninstall แล้วติดตั้งใหม่ และห้ามเปลี่ยน slug `oneto3d_ha_api` ค่า `ha_api_key`, เครื่องพิมพ์, CUPS, webhook เดิมจะอยู่ รุ่นใหม่เติมช่อง `pdf_render_secret` กับ `gotenberg_url` เท่านั้น

เพิ่ม `version` ใน `config.yaml` ทุกครั้งก่อนเผยแพร่รุ่นใหม่ เพื่อให้ Supervisor เสนออัปเดต.

## HTML → PDF (รุ่น 0.2.0)

Chromium อยู่รีโปแยก [oneto3d-ha-pdf-api](https://github.com/natanon04/oneto3d-ha-pdf-api.git) — เพิ่ม URL นั้นใน Add-on Store แล้วติดตั้ง **Oneto3D Gotenberg** และ **Oneto3D HA PDF API** (พอร์ต 8020). Tracking API นี้ยังรับ `POST /v1/html-to-pdf` ได้ถ้าชี้ `gotenberg_url` ไป `http://127.0.0.1:3000` อย่าสร้าง Tunnel ไปพอร์ต 3000

| ช่อง | ค่า |
| --- | --- |
| `pdf_render_secret` | สุ่มใหม่ คนละค่ากับ `ha_api_key` — ใส่ใน Plesk ของ **admin และ app** เป็น `PDF_RENDER_SECRET` |
| `gotenberg_url` | `http://127.0.0.1:3000` |

เว็บเรียก `POST /v1/html-to-pdf` ด้วย `Authorization: Bearer $PDF_RENDER_SECRET` บอดี้ JSON `html`, `paper_width_mm`, `paper_height_mm` ได้ไฟล์ `application/pdf`

`POST /v1/document-prints` ยังใช้ `ha_api_key` ของแอดมินเท่านั้น ส่ง PDF เข้าคิว CUPS (`FlashLabel_Y486BT`, `Canon_E4570_A5`). ค่า `cups_server` เริ่มต้น `127.0.0.1`. ถ้าค่ายังเป็น `labelprint.local` ให้เปลี่ยนเองแล้ว Restart. อย่ารัน `scripts/print-agent.mjs` คู่กัน.

## อุณหภูมิ เลเยอร์ และเส้นใน AMS (รุ่น 0.3.0)

กด **Update** แล้วใช้ได้เลย ไม่ต้องแก้ `ha_printers_json` add-on ดูชื่อจาก `status_entity`: ถ้าเป็น `sensor.cola_print_status` จะอ่าน `sensor.cola_nozzle_temperature`, `_nozzle_target_temperature`, `_bed_temperature`, `_bed_target_temperature`, `_chamber_temperature`, `_current_layer`, `_total_layer_count` และ `_speed_profile`

ม้วนนอกหาจาก sensor ที่ลงท้ายด้วย `_external_spool` และ AMS หาเองจาก sensor ที่ลงท้ายด้วย `_tray_1` ถึง `_tray_4` ถ้ามี AMS หลายตัวที่ชื่อไม่ขึ้นต้นด้วยชื่อเครื่อง ให้ใส่ `"ams_prefix"` ในเครื่องนั้น เช่น `sensor.p2s_ams_1_tray_1` ใส่ `"ams_prefix": "p2s_ams_1"`

ค่าที่ Home Assistant ไม่มีจะเป็น null และเว็บจะไม่แสดง

## ภาพจากกล้องเครื่องพิมพ์ (รุ่น 0.4.0)

1. ที่หน้าจอเครื่อง P2S เข้า **Settings → LAN Only** แล้วเปิด **LAN Only Liveview** อย่าเปิดโหมด LAN Only ทั้งโหมด เพราะเครื่องจะหลุดจาก Bambu Cloud
2. ใน Home Assistant ดูว่า `camera.cola_camera` มีภาพ ถ้ายังเป็น unavailable ให้ Reload ตัวเชื่อม Bambu Lab
3. กด **Update** ที่ add-on นี้

ไม่ต้องแก้ `ha_printers_json` add-on อ่าน `camera.cola_camera` จากชื่อ `sensor.cola_print_status` ถ้ากล้องใช้ชื่ออื่นให้ใส่ `"camera_entity"` ในเครื่องนั้น เฟิร์มแวร์ใหม่อาจปิด Liveview เอง ถ้าภาพหายหลังอัปเดตให้ตรวจข้อ 1 ก่อน

## วิดีโอสด (รุ่น 0.4.0)

ใส่ `live_sources_json` ในหน้าตั้งค่า add-on แล้ว Restart ค่าว่างคือปิดวิดีโอสด ภาพนิ่งยังใช้ได้

```json
[{"id":"cola","host":"IP ของเครื่อง","access_code":"Access Code บนหน้าจอเครื่อง"}]
```

- `id` ต้องตรงกับ `id` ใน `ha_printers_json` ดู IP และ Access Code ที่หน้าจอเครื่อง **Settings → LAN Only** และจอง IP นี้ไว้ที่เราเตอร์ ถ้า Access Code เปลี่ยนต้องแก้ที่นี่ด้วย
- เว็บเริ่มด้วยวิดีโอผ่าน WebSocket แล้วสลับไปต่อตรงด้วย WebRTC เองเมื่อเน็ตรองรับ ไม่ต้องเปิดพอร์ตที่เราเตอร์
- ปิด `live_websocket_fallback` ถ้าไม่ต้องการให้วิดีโอวิ่งผ่าน Cloudflare Tunnel เน็ตที่ต่อตรงไม่ได้จะเห็นภาพนิ่ง ข้อกำหนด CDN ของ Cloudflare จำกัดการส่งวิดีโอสำหรับลูกค้าที่ไม่ใช่ Enterprise
- ดูพร้อมกันได้ไม่เกิน 3 จอ ทุกจอใช้เน็ตขาออกของร้าน
- การต่อตรงทำให้คนที่ดูอาจเห็น IP เน็ตของร้าน

## ไฟในเครื่องและพัดลมดูดความร้อน (รุ่น 0.5.0)

ไฟในเครื่องใช้ได้หลังกด **Update** (อ่าน `light.cola_chamber_light` จาก `status_entity` ถ้าใช้ชื่ออื่นให้ใส่ `"light_entity"`)

พัดลม ESP32 ให้เพิ่ม `"fan_prefix": "bambu_p2s_chamber_fan"` ในเครื่องนั้นใน `ha_printers_json` แล้ว Restart

add-on เตือนเฉพาะตอนพิมพ์หรือหยุดชั่วคราว และต้องผิดต่อเนื่อง 60 วินาที: ร้อนเกิน (ใช้อุณหภูมิจากเครื่องพิมพ์), พัดลมติด, พัดลมหลุด, อุณหภูมิที่พัดลมได้รับต่างจากเครื่องเกิน 3°C และพัดลมถูกปิด เกณฑ์ร้อนเกินเริ่มต้นคือ PLA/PETG 45°C แก้ได้ที่ `fan_temp_limits_json` เช่น `{"PLA":45,"PETG":48}`

การเตือนส่งไปที่ `/api/webhooks/ha-alert` โดยใช้ `ha_webhook_url` (ต้องลงท้ายด้วย `/ha-printer`) และ `ha_webhook_secret` เดิม ต้อง deploy แอดมินที่มีเส้นนี้ด้วย

## REST ที่เว็บใช้

| เส้น | คีย์ | ใครเรียก |
| --- | --- | --- |
| `GET /health` | ไม่มี | ตรวจว่า API และ Gotenberg พร้อม |
| `GET /docs` | ไม่มี (ถ้าเปิด docs) | Swagger |
| `GET /v1/printers` | `ha_api_key` | admin |
| `GET /v1/printers/{id}` | `ha_api_key` | admin |
| `GET /v1/printers/{id}/snapshot` | `ha_api_key` | admin |
| `GET /v1/printers/{id}/cover` | `ha_api_key` | admin |
| `POST /v1/printers/{id}/live` | `ha_api_key` | admin |
| `WS /v1/live` | ตั๋วใช้ครั้งเดียว 60 วินาที | เบราว์เซอร์ของพนักงาน |
| `POST /v1/printers/{id}/light` | `ha_api_key` | admin |
| `GET/POST /v1/printers/{id}/fan` | `ha_api_key` | admin |
| `POST /v1/html-to-pdf` | `pdf_render_secret` | admin และ app |
| `POST /v1/document-prints` | `ha_api_key` | admin |

Cloudflare Tunnel สำหรับ `ha-api.oneto3d.com` ชี้ FastAPI `:8010` เท่านั้น
