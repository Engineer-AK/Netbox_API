# Запускать осторожно!!!
import json
from datetime import datetime
import urllib3
import requests

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

NETBOX_URL = "https://ваш домен netbox"
TOKEN = "nbt_" # Токен доступа начинается на nbt_

OLD_DEVICE_ID = 1111 # ваше старое устройство
NEW_DEVICE_ID = 2222 # ваше новое устройство
DRY_RUN = True  # Сначала True (бэкап сделается в любом случае), затем False для переноса

PORT_MAP = {
    # "старый_порт": "новый_порт",
}

session = requests.Session()
session.headers.update({
    "Authorization": f"Token {TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
})
session.verify = False

old_ifaces = session.get(f"{NETBOX_URL}/api/dcim/interfaces/?device_id={OLD_DEVICE_ID}&limit=0").json()["results"]
new_ifaces = session.get(f"{NETBOX_URL}/api/dcim/interfaces/?device_id={NEW_DEVICE_ID}&limit=0").json()["results"]
new_map = {iface["name"]: iface for iface in new_ifaces}

# --- ШАГ 1: Сохранение резервной копии в JSON-файл ---
backup_data = []
for old_if in old_ifaces:
    cable = old_if.get("cable")
    if not cable:
        continue
    full_cable = session.get(f"{NETBOX_URL}/api/dcim/cables/{cable['id']}/").json()
    backup_data.append({
        "old_device_id": OLD_DEVICE_ID,
        "old_interface_id": old_if["id"],
        "old_interface_name": old_if["name"],
        "cable": full_cable,
    })

backup_filename = f"backup_cables_{OLD_DEVICE_ID}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
with open(backup_filename, "w", encoding="utf-8") as f:
    json.dump(backup_data, f, ensure_ascii=False, indent=2)

print(f"[BACKUP] Сохранено подключений: {len(backup_data)} в файл {backup_filename}\n")

# --- ШАГ 2: Перенос подключений на новое устройство ---
for item in backup_data:
    old_if_id = item["old_interface_id"]
    old_if_name = item["old_interface_name"]
    cable_data = item["cable"]
    cable_id = cable_data["id"]

    target_name = PORT_MAP.get(old_if_name, old_if_name)
    new_if = new_map.get(target_name)

    if not new_if:
        print(f"[ПРОПУСК] Порт '{target_name}' (для {old_if_name}) не найден на устройстве {NEW_DEVICE_ID}")
        continue

    if new_if.get("cable"):
        print(f"[ОШИБКА] Порт {target_name} на устройстве {NEW_DEVICE_ID} уже занят!")
        continue

    if DRY_RUN:
        print(f"[ТЕСТ] Кабель #{cable_id}: {old_if_name} ---> {target_name}")
        continue

    for side in ("a_terminations", "b_terminations"):
        for term in cable_data[side]:
            if term["object_id"] == old_if_id:
                term["object_id"] = new_if["id"]

    resp = session.patch(
        f"{NETBOX_URL}/api/dcim/cables/{cable_id}/",
        json={
            "a_terminations": cable_data["a_terminations"],
            "b_terminations": cable_data["b_terminations"],
        },
    )

    if resp.status_code == 200:
        print(f"[OK] Кабель #{cable_id} перенесён: {old_if_name} -> {target_name}")
    else:
        print(f"[ОШИБКА] Кабель #{cable_id}: {resp.status_code} {resp.text}")
