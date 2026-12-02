# Launch with caution!!!
import json
from datetime import datetime
import urllib3
import requests

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

NETBOX_URL = "https://you_domian_netbox.com"
TOKEN = "you_token" # The correct format is the new v2-token format introduced in NetBox 4.x (which begins with the prefix `nbt_` and is passed via the `Bearer` header).

OLD_DEVICE_ID = 1111 # change to your own
NEW_DEVICE_ID = 2222 # change to your own
DRY_RUN = True  # First True (a backup will be created in any case), then False for the transfer

PORT_MAP = {
    # "old_port": "new_port",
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

# --- STEP 1: Saving a backup to a JSON file ---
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

print(f"[BACKUP] Saved connections: {len(backup_data)} to a file {backup_filename}\n")

# --- STEP 2: Transferring connections to the new device ---
for item in backup_data:
    old_if_id = item["old_interface_id"]
    old_if_name = item["old_interface_name"]
    cable_data = item["cable"]
    cable_id = cable_data["id"]

    target_name = PORT_MAP.get(old_if_name, old_if_name)
    new_if = new_map.get(target_name)

    if not new_if:
        print(f"[PASS] Port '{target_name}' (для {old_if_name}) not found on the device {NEW_DEVICE_ID}")
        continue

    if new_if.get("cable"):
        print(f"[ERROR] Port {target_name} on the device {NEW_DEVICE_ID} already taken!")
        continue

    if DRY_RUN:
        print(f"[ТЕСТ] Cable #{cable_id}: {old_if_name} ---> {target_name}")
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
        print(f"[OK] Cable #{cable_id} rescheduled: {old_if_name} -> {target_name}")
    else:
        print(f"[ERROR] Cable #{cable_id}: {resp.status_code} {resp.text}")
