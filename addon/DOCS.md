# Oneto3D HA Tracking API

เพิ่ม Git URL `https://github.com/natanon04/oneto3d-ha-api.git` ใน **Settings → Add-ons → Add-on Store → ⋮ → Repositories** แล้วติดตั้ง Oneto3D HA Tracking API.

ตั้ง `ha_api_key` เป็นคีย์สุ่มที่ใช้ร่วมกับเว็บ และตั้ง `ha_printers_json` เป็น JSON array ของเครื่องและ entity IDs ตาม `.env.example` จากนั้นเริ่ม add-on. ถ้าต้องการ Tag อัตโนมัติ ให้ตั้ง `ha_webhook_url` เป็น `https://admin.oneto3d.com/api/webhooks/ha-printer` และตั้ง `ha_webhook_secret` ให้ตรงกับ `HA_WEBHOOK_SECRET` ของแอดมิน — add-on จะยิง webhook เมื่อสถานะหรือ `task_name` เปลี่ยน (ไม่ใช่ cron ของ admin). **Cron** `ha-sync` บน admin (`/api/cron/ha-sync`) ตั้งแยกที่ **Plesk Scheduled Tasks** ด้วย `CRON_SECRET`; รายละเอียดใน `oneto3d_webapp/docs/PRINT_AUTO_TAG_DEPLOY.md`. ค่าเริ่มต้นใช้ Supervisor API และ token ที่ Supervisor จัดให้; ตรวจ `/health` และเรียก `/v1/printers` ด้วย Bearer key. เปิด `ha_enable_docs` เพื่อใช้ Swagger ที่ `/docs`. ตั้ง tunnel แยกตามแผน.

รุ่น **0.1.4** รับ `POST /v1/document-prints` จากแอดมินแล้วส่ง PDF เข้า CUPS ใน LAN (`cups_server` ค่าเริ่มต้น `labelprint.local`, คิวที่อนุญาต `FlashLabel_Y486BT` และ `Canon_E4570_A5`). Add-on ใช้ `host_network` เพื่อเข้าถึง CUPS — อย่ารัน `scripts/print-agent.mjs` คู่กันถ้าแอดมินดันผ่าน ha-api แล้ว จะพิมพ์ซ้ำ.

เพิ่ม `version` ใน `config.yaml` ทุกครั้งก่อนเผยแพร่รุ่นใหม่ เพื่อให้ Supervisor เสนออัปเดต.
