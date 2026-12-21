# Oneto3D HA Tracking API

เพิ่ม Git URL `https://github.com/natanon04/oneto3d-ha-api.git` ใน **Settings → Add-ons → Add-on Store → ⋮ → Repositories** แล้วติดตั้ง Oneto3D HA Tracking API.

ตั้ง `ha_api_key` เป็นคีย์สุ่มที่ใช้ร่วมกับเว็บ และตั้ง `ha_printers_json` เป็น JSON array ของเครื่องและ entity IDs ตาม `.env.example` จากนั้นเริ่ม add-on. ถ้าต้องการ Tag อัตโนมัติ ให้ตั้ง `ha_webhook_url` เป็น `https://admin.oneto3d.com/api/webhooks/ha-printer` และตั้ง `ha_webhook_secret` ให้ตรงกับ `HA_WEBHOOK_SECRET` ของแอดมิน. ค่าเริ่มต้นใช้ Supervisor API และ token ที่ Supervisor จัดให้; ตรวจ `/health` และเรียก `/v1/printers` ด้วย Bearer key. เปิด `ha_enable_docs` เพื่อใช้ Swagger ที่ `/docs`. ตั้ง tunnel แยกตามแผน.

เพิ่ม `version` ใน `config.yaml` ทุกครั้งก่อนเผยแพร่รุ่นใหม่ เพื่อให้ Supervisor เสนออัปเดต.
