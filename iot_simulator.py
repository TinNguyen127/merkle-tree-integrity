import json
import os
import random
from datetime import datetime
from typing import List

SO_LUONG_CAM_BIEN = 4
SO_LAN_DO_MOI_CAM_BIEN = 4

DUONG_DAN_DU_LIEU_MAU = os.path.join(os.path.dirname(os.path.abspath(__file__)), "du_lieu_mau_cam_bien.json")


def _ma_hoa(ban_ghi: dict) -> bytes:
    return json.dumps(ban_ghi, sort_keys=True, ensure_ascii=False).encode("utf-8")


def sinh_du_lieu_cam_bien(cam_bien_id: str, so_lan_do: int = SO_LAN_DO_MOI_CAM_BIEN) -> List[bytes]:
    ban_ghi = []
    for i in range(so_lan_do):
        ban_ghi.append(_ma_hoa({
            "sensor_id": cam_bien_id,
            "seq": i,
            "temperature": round(random.uniform(24.0, 28.0), 1),
            "humidity": round(random.uniform(55.0, 70.0), 1),
            "timestamp": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        }))
    return ban_ghi


def thu_thap_mot_lo() -> List[bytes]:
    lo = []
    for i in range(SO_LUONG_CAM_BIEN):
        lo.extend(sinh_du_lieu_cam_bien(f"sensor-{i:02d}"))
    return lo


def doc_du_lieu_mau() -> List[bytes]:
    with open(DUONG_DAN_DU_LIEU_MAU, encoding="utf-8") as f:
        return [_ma_hoa(bg) for bg in json.load(f)["ban_ghi"]]
