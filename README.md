# Oneto3D HA Tracking API

FastAPI อ่านสถานะเครื่องพิมพ์จาก Home Assistant แล้วคืนให้ `admin.oneto3d.com`

บริการนี้ไม่เก็บออเดอร์ ไม่สั่งพิมพ์ และไม่เดาว่าเครื่องกำลังพิมพ์ของออเดอร์ใด เมื่อสถานะหรือ `task_name` เปลี่ยน จะแจ้ง `admin.oneto3d.com` ผ่าน webhook ให้เว็บเป็นผู้จับคู่งาน

Git: [https://github.com/natanon04/oneto3d-ha-api.git](https://github.com/natanon04/oneto3d-ha-api.git)

## สัญญา

- `GET /health`
- `GET /v1/printers`
- `GET /v1/printers/{haDeviceId}`

ทุกเส้นทางยกเว้น `/health` ต้องส่ง `Authorization: Bearer $HA_API_KEY`

`admin.oneto3d.com` เรียก API นี้เท่านั้น ไม่เรียก MCP ของ HA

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
3. ติดตั้ง **Oneto3D HA Tracking API** จาก store
4. ตั้ง `ha_api_key` ให้ตรงกับเว็บ, `ha_printers_json` ตาม `.env.example`, และถ้าใช้ Tag อัตโนมัติให้ตั้ง `ha_webhook_url` กับ `ha_webhook_secret` ให้ตรงกับแอดมิน
5. เปิดออกเน็ตที่ `ha-api.oneto3d.com` ด้วย Cloudflare Tunnel คนละตัวกับ Slicer

เพิ่ม `version` ใน `addon/config.yaml` ทุกครั้งก่อนปล่อยรุ่นใหม่

รายละเอียดอยู่ใน [addon/DOCS.md](addon/DOCS.md)
