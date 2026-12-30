# Oneto3D HA Tracking API

FastAPI อ่านสถานะเครื่องพิมพ์ 3D จาก Home Assistant แปลง HTML เป็น PDF ผ่าน Gotenberg ในบ้าน และรับ PDF ใบออเดอร์จากเว็บแล้วส่งเข้า CUPS

บริการนี้ไม่เก็บออเดอร์ และไม่เดาว่าเครื่อง 3D กำลังพิมพ์งานใด เมื่อสถานะหรือ `task_name` เปลี่ยน จะแจ้งแอดมินผ่าน webhook ให้เว็บเป็นผู้จับคู่งาน

Git: [https://github.com/natanon04/oneto3d-ha-api.git](https://github.com/natanon04/oneto3d-ha-api.git)

## สัญญา

- `GET /health` — รวม `pdf.ready`
- `GET /docs` — Swagger เมื่อ `HA_ENABLE_DOCS=true`
- `GET /v1/printers` และ `GET /v1/printers/{haDeviceId}` — Bearer `HA_API_KEY`
- `GET /v1/printers/{haDeviceId}/snapshot` — Bearer `HA_API_KEY` ภาพนิ่งจากกล้องเครื่อง
- `GET /v1/printers/{haDeviceId}/cover` — Bearer `HA_API_KEY` รูปโมเดลของงานที่พิมพ์อยู่
- `POST /v1/printers/{haDeviceId}/live` — Bearer `HA_API_KEY` ออกตั๋วใช้ครั้งเดียวสำหรับ `WS /v1/live` (วิดีโอสด)
- `POST /v1/html-to-pdf` — Bearer `PDF_RENDER_SECRET` คนละค่ากับคีย์พิมพ์
- `POST /v1/document-prints` — Bearer `HA_API_KEY` ดัน PDF เข้าคิว CUPS ที่อนุญาต

`admin.oneto3d.com` และ `app.oneto3d.com` เรียก FastAPI นี้เท่านั้น ไม่เรียก Gotenberg โดยตรง และไม่เรียก MCP ของ HA

Cloudflare Tunnel ของ `ha-api.oneto3d.com` ชี้พอร์ต **8010** เท่านั้น อย่าเปิดพอร์ต 3000 ของ Gotenberg ออกเน็ต

## รันตอนพัฒนา

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
HA_MODE=mock HA_API_KEY=dev-key .venv/bin/uvicorn ha_api.main:app --port 8010
.venv/bin/pytest -q
```

ตอนพัฒนา add-on ใช้ MCP ของ HA ที่ `https://ha.oneto3d.com/api/mcp` ใน Cursor เพื่อดู entity จริง อย่าสั่งพิมพ์จาก MCP

## ติดตั้งบน HAOS

1. Settings → Add-ons → Add-on Store → เมนู ⋮ → Repositories
2. วาง `https://github.com/natanon04/oneto3d-ha-api.git`
3. ติดตั้ง **Oneto3D HA Tracking API** และ **Oneto3D Gotenberg** จาก store
4. กด **Update** เมื่อมีรุ่นใหม่ ห้ามถอนแล้วติดตั้งใหม่ ค่าตั้งเดิมจะอยู่
5. ตั้ง `ha_api_key` ให้ตรงกับแอดมิน, `pdf_render_secret` คนละค่า (ใช้ทั้ง admin และ app), `ha_printers_json` ตาม `.env.example`, และถ้าใช้ Tag อัตโนมัติให้ตั้ง `ha_webhook_url` กับ `ha_webhook_secret` ให้ตรงกับแอดมิน
6. เปิดออกเน็ตที่ `ha-api.oneto3d.com` ด้วย Cloudflare Tunnel คนละตัวกับ Slicer ชี้ `:8010`

เพิ่ม `version` ใน `addon/config.yaml` ทุกครั้งก่อนปล่อยรุ่นใหม่

รายละเอียดอยู่ใน [addon/DOCS.md](addon/DOCS.md)
