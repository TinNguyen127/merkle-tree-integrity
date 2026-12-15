import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from time import perf_counter
from typing import Dict, List, Optional

import gateway
from core import sparse_merkle_tree as smt
from core import merkle_tree as mt

_GOC = os.path.dirname(os.path.abspath(__file__))
TEP_CHUOI = os.path.join(_GOC, "data_store", "chuoi_luu_vet.json")
TEP_TRANG_THAI = os.path.join(gateway.SNAPSHOT_DIR, "chuoi_luu_vet_trang_thai.json")

HANH_DONG_DANG_KY = "Đăng ký lô dữ liệu"
HANH_DONG_XAC_MINH = "Xác minh lô dữ liệu"
KET_QUA_DA_DANG_KY = "Đã ghi Merkle Root lên blockchain"
KET_QUA_TOAN_VEN = "Toàn vẹn"
KET_QUA_CO_THAY_DOI = "Phát hiện thay đổi"

_khoa_ghi = threading.Lock()


def _ms(t0: float) -> float:
    return round((perf_counter() - t0) * 1000, 2)


def ma_hoa_su_kien(su_kien: dict) -> bytes:
    return json.dumps(su_kien, sort_keys=True, ensure_ascii=False).encode("utf-8")


# Đọc, ghi tệp

def _doc_chuoi() -> List:
    if not os.path.exists(TEP_CHUOI):
        return []
    with open(TEP_CHUOI, encoding="utf-8") as f:
        du_lieu = json.load(f)
    if not isinstance(du_lieu, list):
        raise ValueError("Tệp chuỗi lưu vết không đúng định dạng danh sách")
    return du_lieu


def _ghi_chuoi(ds: List) -> None:
    os.makedirs(os.path.dirname(TEP_CHUOI), exist_ok=True)
    with open(TEP_CHUOI, "w", encoding="utf-8") as f:
        json.dump(ds, f, ensure_ascii=False, indent=2)


def _doc_trang_thai() -> Optional[dict]:
    if not os.path.exists(TEP_TRANG_THAI):
        return None
    with open(TEP_TRANG_THAI, encoding="utf-8") as f:
        return json.load(f)


def _ghi_trang_thai(tt: dict) -> None:
    os.makedirs(os.path.dirname(TEP_TRANG_THAI), exist_ok=True)
    with open(TEP_TRANG_THAI, "w", encoding="utf-8") as f:
        json.dump(tt, f, ensure_ascii=False)


# Ghi sự kiện mới
def ghi_su_kien(hanh_dong: str, lo_du_lieu: str, ket_qua: str, mo_ta: str, chi_tiet: Optional[dict] = None) -> dict:
    with _khoa_ghi:
        tt = _doc_trang_thai() or {
            "chuoi_id": datetime.now().strftime("%Y%m%d-%H%M%S"),
            "anchor_id": None, "root": None, "thu_tu": [], "la_smt": {}, "la_co_dien": [],
        }
        so_thu_tu = len(tt["thu_tu"]) + 1
        lan_neo = max(tt.get("lan_neo", 0), len(tt["thu_tu"])) + 1
        su_kien = {
            "ma": f"EVT-{so_thu_tu:04d}",
            "thoi_diem": gateway.bay_gio(),
            "hanh_dong": hanh_dong,
            "lo_du_lieu": lo_du_lieu,
            "ket_qua": ket_qua,
            "mo_ta": mo_ta,
            "chi_tiet": chi_tiet or {},
        }
        gia_tri = ma_hoa_su_kien(su_kien)

        # cây mới gồm các lá đã ghi và lá mới
        t0 = perf_counter()
        la_smt_moi = dict(tt["la_smt"])
        la_smt_moi[su_kien["ma"]] = smt.hash_la(gia_tri)
        root, _ = smt.build_tree_tu_hash_la({k.encode("utf-8"): v for k, v in la_smt_moi.items()})
        ms_smt = _ms(t0)

        t1 = perf_counter()
        la_cd_moi = tt["la_co_dien"] + [mt.hash_la(gia_tri)]
        root_cd, _ = mt.build_tree_tu_hash_la(la_cd_moi)
        ms_cd = _ms(t1)

        t2 = perf_counter()
        for _lan_thu in range(3):
            anchor_id = f"luu-vet-smt-{tt['chuoi_id']}-{lan_neo:04d}"
            anchor_id_cd = f"luu-vet-cd-{tt['chuoi_id']}-{lan_neo:04d}"
            with ThreadPoolExecutor(max_workers=2) as ex:
                f_smt = ex.submit(gateway.ghi_root, anchor_id, root, so_thu_tu)
                f_cd = ex.submit(gateway.ghi_root, anchor_id_cd, root_cd, so_thu_tu)
                kq_smt, kq_cd = f_smt.result(), f_cd.result()
            if kq_smt["ok"] and kq_cd["ok"]:
                break
            if "đã được đăng ký" in (kq_smt["log"] + kq_cd["log"]):
                lan_neo += 1
                continue
            break
        ms_chain = _ms(t2)

        if not (kq_smt["ok"] and kq_cd["ok"]):
            tt["lan_neo"] = lan_neo
            _ghi_trang_thai(tt)
            return {"ok": False, "log": (kq_smt["log"] if not kq_smt["ok"] else kq_cd["log"]),
                    "anchor_id": anchor_id, "anchor_id_cd": anchor_id_cd,
                    "ms_smt": ms_smt, "ms_cd": ms_cd, "ms_chain": ms_chain}

        try:
            ds = _doc_chuoi()
        except (ValueError, json.JSONDecodeError):
            ds = []
        ds.append(su_kien)
        _ghi_chuoi(ds)

        tt.update({
            "anchor_id": anchor_id, "root": root,
            "anchor_id_cd": anchor_id_cd, "root_cd": root_cd,
            "lan_neo": lan_neo,
            "thu_tu": tt["thu_tu"] + [su_kien["ma"]],
            "la_smt": la_smt_moi,
            "la_co_dien": la_cd_moi,
        })
        _ghi_trang_thai(tt)

        return {"ok": True, "su_kien": su_kien, "so_su_kien": so_thu_tu,
                "anchor_id": anchor_id, "root": root, "anchor_id_cd": anchor_id_cd, "root_cd": root_cd,
                "ms_smt": ms_smt, "ms_cd": ms_cd, "ms_chain": ms_chain}


# Xem chuỗi
def xem_chuoi() -> dict:
    tt = _doc_trang_thai()
    try:
        ds = _doc_chuoi()
        loi = None
    except (ValueError, json.JSONDecodeError) as e:
        ds, loi = [], f"Tệp chuỗi lưu vết bị hỏng định dạng: {e}"
    return {
        "ok": loi is None, "error": loi, "su_kien": ds,
        "anchor_id": tt["anchor_id"] if tt else None,
        "root_da_neo": tt["root"] if tt else None,
        "anchor_id_cd": tt.get("anchor_id_cd") if tt else None,
        "root_cd_da_neo": tt.get("root_cd") if tt else None,
        "so_su_kien_da_neo": len(tt["thu_tu"]) if tt else 0,
    }


def lan_toan_ven_gan_nhat(lo_du_lieu: str) -> Optional[str]:
    """Thời điểm gần nhất lô dữ liệu còn nguyên vẹn."""
    try:
        ds = _doc_chuoi()
    except (ValueError, json.JSONDecodeError):
        return None
    moc = None
    for sk in ds:
        if not isinstance(sk, dict) or sk.get("lo_du_lieu") != lo_du_lieu:
            continue
        if sk.get("hanh_dong") == HANH_DONG_DANG_KY or sk.get("ket_qua") == KET_QUA_TOAN_VEN:
            moc = sk.get("thoi_diem")
    return moc


# Kiểm tra chuỗi lưu vết
def kiem_tra_chuoi() -> dict:
    """Đối chiếu chuỗi hiện tại với hai Merkle Root trên sổ cái, phân loại sự kiện bị sửa, xóa, chèn."""
    tt = _doc_trang_thai()
    if not tt or not tt.get("anchor_id"):
        return {"ok": False, "error": "Chuỗi lưu vết chưa có sự kiện nào — hãy thu thập/xác minh dữ liệu ở mục 01 trước"}

    #Đọc hai Merkle Root trên sổ cái
    t_doc = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_smt = ex.submit(gateway.doc_root, tt["anchor_id"])
        f_cd = ex.submit(gateway.doc_root, tt["anchor_id_cd"]) if tt.get("anchor_id_cd") else None
        kq_chain = f_smt.result()
        kq_chain_cd = f_cd.result() if f_cd else None
    ms_doc_chain = _ms(t_doc)
    if not kq_chain["found"]:
        return {"ok": False, "error": kq_chain["error"]}
    if kq_chain_cd is not None and not kq_chain_cd["found"]:
        return {"ok": False, "error": kq_chain_cd["error"]}
    root_chain = kq_chain["record"]["root"]

    #Dựng lại cây đã ghi, đối chiếu với sổ cái
    t0 = perf_counter()
    la_neo = {k.encode("utf-8"): v for k, v in tt["la_smt"].items()}
    root_trang_thai, nut_neo = smt.build_tree_tu_hash_la(la_neo)
    trang_thai_khop_chain = root_trang_thai == root_chain

    # Dựng SMT từ nội dung tệp hiện tại
    try:
        ds = _doc_chuoi()
        tep_hong = None
    except (ValueError, json.JSONDecodeError) as e:
        ds, tep_hong = [], str(e)

    muc = []  # (ma, gia_tri_bytes)
    for i, sk in enumerate(ds):
        ma = sk.get("ma") if isinstance(sk, dict) else None
        muc.append((str(ma) if ma else f"(không có mã, vị trí {i})", ma_hoa_su_kien(sk) if isinstance(sk, dict) else json.dumps(sk).encode()))

    items_hien_tai = {ma.encode("utf-8"): v for ma, v in muc}
    root_hien_tai = smt.build_tree(items_hien_tai)[0] if items_hien_tai else None
    ms_dung_cay = _ms(t0)

    co_trung_ma = len(items_hien_tai) != len(muc)
    hop_le = (root_hien_tai == root_chain) and not co_trung_ma and tep_hong is None

    # Phân loại theo khóa bằng proof SMT
    t1 = perf_counter()
    sai_lech = []
    if not hop_le:
        nhom: Dict[str, List[bytes]] = {}
        for ma, v in muc:
            nhom.setdefault(ma, []).append(v)

        for ma, cac_gia_tri in nhom.items():
            khoa = ma.encode("utf-8")
            proof = smt.generate_proof(nut_neo, khoa)
            if ma in tt["la_smt"]:
                khop = [v for v in cac_gia_tri if smt.verify_membership_proof(khoa, v, proof, root_chain)]
                if not khop:
                    sai_lech.append({
                        "ma": ma, "loai": "SỬA",
                        "bang_chung": "Proof thành viên thất bại: nội dung hiện tại không khớp root đã neo",
                        "hash_da_neo": tt["la_smt"][ma], "hash_hien_tai": smt.hash_la(cac_gia_tri[0]),
                    })
                # mọi bản trùng mã còn lại là bản chèn thêm
                for _ in range(len(cac_gia_tri) - 1):
                    sai_lech.append({"ma": ma, "loai": "CHÈN",
                                     "bang_chung": "Trùng mã với 1 sự kiện đã neo — bản sao được chèn thêm"})
            else:
                chung_minh = smt.verify_non_membership_proof(khoa, proof, root_chain)
                for v in cac_gia_tri:
                    sai_lech.append({
                        "ma": ma, "loai": "CHÈN",
                        "bang_chung": ("Proof không-thành-viên hợp lệ: mã này CHƯA TỪNG có trong chuỗi đã neo"
                                       if chung_minh else "Mã không có trong danh sách đã neo"),
                        "hash_hien_tai": smt.hash_la(v),
                    })
        ma_hien_tai = {ma for ma, _ in muc}
        for ma in tt["thu_tu"]:
            if ma not in ma_hien_tai:
                khoa = ma.encode("utf-8")
                proof = smt.generate_proof(nut_neo, khoa)
                da_tung_co = smt.verify_membership_proof_tu_hash_la(khoa, tt["la_smt"][ma], proof, root_chain)
                sai_lech.append({
                    "ma": ma, "loai": "XÓA",
                    "bang_chung": ("Proof thành viên với hash đã neo hợp lệ: sự kiện từng tồn tại nhưng nay không còn trong tệp"
                                   if da_tung_co else "Mã đã neo nhưng không còn trong tệp"),
                    "hash_da_neo": tt["la_smt"][ma],
                })
    ms_truy_vet = _ms(t1)

    # Merkle Tree cổ điển: đối chiếu theo vị trí
    t2 = perf_counter()
    root_cd_trang_thai, levels_cd = mt.build_tree_tu_hash_la(tt["la_co_dien"])
    tren_chain = kq_chain_cd is not None
    root_cd_chain = kq_chain_cd["record"]["root"] if tren_chain else root_cd_trang_thai
    root_cd_hien_tai = mt.build_tree_tu_hash_la([mt.hash_la(v) for _, v in muc])[0] if muc else None
    hop_le_cd = root_cd_hien_tai == root_cd_chain and tep_hong is None
    co_dien = {
        "tren_chain": tren_chain, "anchor_id": tt.get("anchor_id_cd"),
        "root_tren_chain": root_cd_chain, "root_hien_tai": root_cd_hien_tai,
        "trang_thai_khop_chain": root_cd_trang_thai == root_cd_chain,
        "hop_le": hop_le_cd, "vi_tri_sai": [], "chi_tiet": [],
        "so_la_da_neo": len(tt["la_co_dien"]), "so_la_hien_tai": len(muc),
        "so_buoc_proof": len(levels_cd) - 1,
    }
    if not hop_le_cd:
        for i, (ma, v) in enumerate(muc):
            if i >= len(tt["la_co_dien"]) or not mt.verify_proof(v, mt.generate_proof(levels_cd, i), root_cd_chain):
                co_dien["vi_tri_sai"].append(i)
        co_dien["vi_tri_sai"] += list(range(len(muc), len(tt["la_co_dien"])))
        ma_bi_can_thiep = {x["ma"] for x in sai_lech}
        co_dien["chi_tiet"] = [{
            "vi_tri": i,
            "ma_tai_vi_tri": muc[i][0] if i < len(muc) else None,
            "bao_nham": i < len(muc) and muc[i][0] not in ma_bi_can_thiep,
        } for i in co_dien["vi_tri_sai"]]
    co_dien["ms"] = _ms(t2)

    thu_tu_loai = {"SỬA": 0, "XÓA": 1, "CHÈN": 2}
    sai_lech.sort(key=lambda x: (x["ma"], thu_tu_loai[x["loai"]]))

    return {
        "ok": True, "hop_le": hop_le, "anchor_id": tt["anchor_id"],
        "root_tren_chain": root_chain, "root_hien_tai": root_hien_tai,
        "trang_thai_khop_chain": trang_thai_khop_chain and co_dien["trang_thai_khop_chain"], "tep_hong": tep_hong,
        "so_su_kien_da_neo": len(tt["thu_tu"]), "so_su_kien_hien_tai": len(muc),
        "sai_lech": sai_lech, "co_dien": co_dien,
        "ms_doc_chain": ms_doc_chain, "ms_dung_cay": ms_dung_cay, "ms_truy_vet": ms_truy_vet,
    }
