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

## REST ที่เว็บใช้

| เส้น | คีย์ | ใครเรียก |
| --- | --- | --- |
| `GET /health` | ไม่มี | ตรวจว่า API และ Gotenberg พร้อม |
| `GET /docs` | ไม่มี (ถ้าเปิด docs) | Swagger |
| `GET /v1/printers` | `ha_api_key` | admin |
| `GET /v1/printers/{id}` | `ha_api_key` | admin |
| `POST /v1/html-to-pdf` | `pdf_render_secret` | admin และ app |
| `POST /v1/document-prints` | `ha_api_key` | admin |

Cloudflare Tunnel สำหรับ `ha-api.oneto3d.com` ชี้ FastAPI `:8010` เท่านั้น
