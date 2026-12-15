import argparse
import json
import os
import sys
from datetime import datetime

_GOC = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_STORE_DIR = os.path.join(_GOC, "data_store")
NHAT_KY_TAN_CONG = os.path.join(_GOC, "nhat_ky_tan_cong.jsonl")
TEN_TEP_CHUOI = "chuoi_luu_vet.json"
TEN_CON_TRO_LO = "_lo_moi_nhat.json"


class LoiTanCong(Exception):
    pass


def _bay_gio():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _ghi_nhat_ky(entry: dict):
    entry = {"thoi_diem_thuc_hien": _bay_gio(), **entry}
    with open(NHAT_KY_TAN_CONG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# Sửa một bản ghi trong lô dữ liệu

def sua_du_lieu(data_dir: str, vi_tri: int, gia_tri_moi: str, record_id: str = None) -> dict:
    if record_id is None:
        con_tro = os.path.join(data_dir, TEN_CON_TRO_LO)
        if not os.path.exists(con_tro):
            raise LoiTanCong("Chưa có lô dữ liệu nào trong kho")
        with open(con_tro) as f:
            record_id = json.load(f)["record_id"]

    duong_dan = os.path.join(data_dir, f"{record_id}.json")
    if not os.path.exists(duong_dan):
        raise LoiTanCong(f"Không tìm thấy tệp {duong_dan}")
    with open(duong_dan, encoding="utf-8") as f:
        ds = json.load(f)
    if not (0 <= vi_tri < len(ds)):
        raise LoiTanCong(f"Vị trí {vi_tri} không hợp lệ (lô có {len(ds)} bản ghi, vị trí 0–{len(ds) - 1})")

    truoc = ds[vi_tri]
    try:
        so = float(gia_tri_moi)
        ban_ghi = json.loads(truoc)
        cu = ban_ghi.get("temperature")
        ban_ghi["temperature"] = so
        sau = json.dumps(ban_ghi, sort_keys=True, ensure_ascii=False)
        mo_ta = f"Đổi nhiệt độ {cu} → {so}"
    except (ValueError, TypeError, AttributeError):
        sau = gia_tri_moi
        mo_ta = "Thay toàn bộ nội dung bản ghi"

    ds[vi_tri] = sau
    with open(duong_dan, "w", encoding="utf-8") as f:
        json.dump(ds, f, ensure_ascii=False)

    kq = {"doi_tuong": "du-lieu", "record_id": record_id, "vi_tri": vi_tri,
          "mo_ta": mo_ta, "truoc": truoc, "sau": sau}
    _ghi_nhat_ky(kq)
    return kq


# Sửa, xóa, chèn sự kiện trong chuỗi lưu vết

def sua_luu_vet(data_dir: str, hanh_vi: str, ma: str, noi_dung: str = "Toàn vẹn") -> dict:
    duong_dan = os.path.join(data_dir, TEN_TEP_CHUOI)
    if not os.path.exists(duong_dan):
        raise LoiTanCong("Chưa có chuỗi lưu vết trong kho")
    with open(duong_dan, encoding="utf-8") as f:
        ds = json.load(f)

    vi_tri = next((i for i, sk in enumerate(ds) if isinstance(sk, dict) and sk.get("ma") == ma), None)

    if hanh_vi == "sua":
        if vi_tri is None:
            raise LoiTanCong(f"Không có sự kiện {ma} để sửa")
        truoc = ds[vi_tri].get("ket_qua")
        ds[vi_tri]["ket_qua"] = noi_dung
        mo_ta = f"Sửa kết quả của {ma}: \"{truoc}\" → \"{noi_dung}\""
    elif hanh_vi == "xoa":
        if vi_tri is None:
            raise LoiTanCong(f"Không có sự kiện {ma} để xóa")
        truoc = ds.pop(vi_tri)
        mo_ta = f"Xóa sự kiện {ma} khỏi chuỗi"
    elif hanh_vi == "chen":
        if vi_tri is not None:
            raise LoiTanCong(f"Mã {ma} đã tồn tại — hãy dùng 1 mã mới (vd: EVT-0002b)")
        # chèn theo thứ tự mã, dùng thời điểm và lô của sự kiện đứng trước
        cho = sum(1 for sk in ds if isinstance(sk, dict) and str(sk.get("ma", "")) < ma)
        mau = ds[cho - 1] if cho > 0 else {}
        gia = {
            "ma": ma, "thoi_diem": mau.get("thoi_diem", _bay_gio()),
            "hanh_dong": "Xác minh lô dữ liệu", "lo_du_lieu": mau.get("lo_du_lieu", ""),
            "ket_qua": noi_dung, "mo_ta": "", "chi_tiet": {},
        }
        ds.insert(cho, gia)
        truoc = None
        mo_ta = f"Chèn sự kiện giả {ma} vào vị trí {cho}"
    else:
        raise LoiTanCong("Hành vi phải là: sua | xoa | chen")

    with open(duong_dan, "w", encoding="utf-8") as f:
        json.dump(ds, f, ensure_ascii=False, indent=2)

    kq = {"doi_tuong": "luu-vet", "hanh_vi": hanh_vi, "ma": ma, "mo_ta": mo_ta,
          "truoc": truoc, "noi_dung": noi_dung if hanh_vi != "xoa" else None}
    _ghi_nhat_ky(kq)
    return kq


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Mô phỏng can thiệp trái phép vào kho dữ liệu (độc lập với hệ thống).")
    parser.add_argument("--data-dir", default=DEFAULT_DATA_STORE_DIR, help="Thư mục data_store (mặc định: cạnh script)")
    sub = parser.add_subparsers(dest="doi_tuong", required=True)

    p1 = sub.add_parser("du-lieu", help="Sửa 1 bản ghi trong lô dữ liệu")
    p1.add_argument("vi_tri", type=int)
    p1.add_argument("gia_tri_moi", help="Số (đổi nhiệt độ) hoặc chuỗi bất kỳ (thay cả bản ghi)")
    p1.add_argument("--lo", default=None, help="Mã lô (mặc định: lô mới nhất)")

    p2 = sub.add_parser("luu-vet", help="Sửa / xóa / chèn sự kiện trong chuỗi lưu vết")
    p2.add_argument("hanh_vi", choices=["sua", "xoa", "chen"])
    p2.add_argument("ma", help="Mã sự kiện, vd EVT-0003 (chen: mã mới, vd EVT-0002b)")
    p2.add_argument("noi_dung", nargs="?", default="Toàn vẹn")

    args = parser.parse_args()
    try:
        if args.doi_tuong == "du-lieu":
            kq = sua_du_lieu(args.data_dir, args.vi_tri, args.gia_tri_moi, args.lo)
        else:
            kq = sua_luu_vet(args.data_dir, args.hanh_vi, args.ma, args.noi_dung)
    except LoiTanCong as e:
        print(f"[ATTACKER] Lỗi: {e}")
        sys.exit(1)

    print(f"[ATTACKER] {kq['mo_ta']}")
    print("[ATTACKER] Hệ thống KHÔNG được báo trước điều này.")
