import hashlib
import json
import os
import re
from datetime import datetime
from functools import wraps

from flask import Flask, jsonify, render_template, request

import attacker
import chain_of_custody as luu_vet
import gateway
import iot_simulator as iot
from core.merkle_tree import build_tree, hash_la

app = Flask(__name__)

_GOC = os.path.dirname(os.path.abspath(__file__))
DATA_STORE_DIR = os.path.join(_GOC, "data_store")
CON_TRO_LO = os.path.join(DATA_STORE_DIR, attacker.TEN_CON_TRO_LO)


# Tiện ích

def rut(h, n=10):
    return (h[:n] + "…") if h else "—"


def buoc(tp, tieu_de, chi_tiet="", ms=None, tt="ok", canh=None):
    return {"tp": tp, "tieu_de": tieu_de, "chi_tiet": chi_tiet, "ms": ms, "tt": tt, "canh": canh}


def json_loi(f):
    @wraps(f)
    def boc(*a, **kw):
        try:
            return f(*a, **kw)
        except attacker.LoiTanCong as e:
            return jsonify({"ok": False, "error": str(e)})
        except Exception as e:
            return jsonify({"ok": False, "error": f"{type(e).__name__}: {e}"}), 500
    return boc


def _rut_cay(levels, n=8):
    return [[h[:n] for h in tang] for tang in levels] if levels else None


def _luu_lo(record_id, blocks):
    os.makedirs(DATA_STORE_DIR, exist_ok=True)
    with open(os.path.join(DATA_STORE_DIR, f"{record_id}.json"), "w", encoding="utf-8") as f:
        json.dump([b.decode("utf-8") for b in blocks], f, ensure_ascii=False)
    with open(CON_TRO_LO, "w") as f:
        json.dump({"record_id": record_id}, f)


def _lo_moi_nhat():
    if not os.path.exists(CON_TRO_LO):
        return None, None, None
    with open(CON_TRO_LO) as f:
        record_id = json.load(f)["record_id"]
    duong_dan = os.path.join(DATA_STORE_DIR, f"{record_id}.json")
    with open(duong_dan, encoding="utf-8") as f:
        blocks = [s.encode("utf-8") for s in json.load(f)]
    mtime = datetime.fromtimestamp(os.path.getmtime(duong_dan)).astimezone().isoformat(timespec="seconds")
    return record_id, blocks, mtime


def _buoc_luu_vet(ev):
    if not ev["ok"]:
        return [buoc("lv", "Ghi sự kiện vào chuỗi lưu vết", "Không neo được root lên blockchain", tt="bad", canh="gw-lv")]
    sk = ev["su_kien"]
    return [
        buoc("lv", f"Ghi sự kiện {sk['ma']} vào chuỗi lưu vết",
             f"{sk['hanh_dong']} · {sk['ket_qua']} · cập nhật Sparse Merkle Tree và Merkle Tree cổ điển ({ev['so_su_kien']} sự kiện)",
             round(ev["ms_smt"] + ev["ms_cd"], 2), canh="gw-lv"),
        buoc("bc", "Neo 2 root chuỗi lưu vết lên blockchain (2 giao dịch song song)",
             f"SMT {ev['anchor_id']} → {rut(ev['root'])} · cổ điển {ev['anchor_id_cd']} → {rut(ev['root_cd'])}",
             ev["ms_chain"], canh="lv-bc"),
    ]


def _phan_tich(b: bytes):
    try:
        d = json.loads(b)
        return d if isinstance(d, dict) else None
    except ValueError:
        return None


def _ma_da_neo():
    """Thứ tự các mã sự kiện đã ghi lên sổ cái."""
    tt = luu_vet._doc_trang_thai()
    return list(tt["thu_tu"]) if tt else []


def _chuoi_hien_tai():
    try:
        ds = luu_vet._doc_chuoi()
    except (ValueError, json.JSONDecodeError):
        return []
    return [{"ma": str(sk.get("ma")) if sk.get("ma") else f"(không có mã, vị trí {i})", "ket_qua": sk.get("ket_qua")}
            for i, sk in enumerate(ds) if isinstance(sk, dict)]


def _giai_ma_bat_phan(s: str) -> str:
    def doi(m):
        try:
            return bytes(int(x, 8) for x in re.findall(r"\\([0-7]{3})", m.group(0))).decode("utf-8")
        except (UnicodeDecodeError, ValueError):
            return m.group(0)
    return re.sub(r"(?:\\[0-7]{3})+", doi, s or "")


def _rut_loi_chaincode(log: str) -> str:
    log = _giai_ma_bat_phan(log)
    m = re.search(r'message:\s*"([^"]+)"', log or "")
    if m:
        return m.group(1)
    for dong in (log or "").splitlines():
        if "đã được đăng ký" in dong or "ghi đè" in dong:
            return dong.strip()[-300:]
    return (log or "").strip()[-300:]


# Trang chủ và trạng thái

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/trang-thai")
@json_loi
def api_trang_thai():
    kq = gateway.xem_toan_bo_blockchain()
    return jsonify({"ket_noi": kq["found"], "so_ban_ghi": kq.get("so_luong_ban_ghi"),
                    "error": kq.get("error"), "ms": kq["ms"]})


# Xác thực toàn vẹn dữ liệu

@app.route("/api/du-lieu/thu-thap", methods=["POST"])
@json_loi
def api_thu_thap():
    co_dinh = bool((request.get_json(silent=True) or {}).get("co_dinh"))
    blocks = iot.doc_du_lieu_mau() if co_dinh else iot.thu_thap_mot_lo()
    record_id = "iot-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    n = len(blocks)

    kq = gateway.dang_ky_du_lieu(record_id, blocks)
    levels = kq["levels"]
    luong = [
        buoc("iot", "Cảm biến gửi dữ liệu",
             f"{iot.SO_LUONG_CAM_BIEN} cảm biến × {iot.SO_LAN_DO_MOI_CAM_BIEN} lần đo = {n} bản ghi"
             + (" (bộ dữ liệu mẫu cố định)" if co_dinh else "")),
        buoc("gw", "Băm từng bản ghi bằng SHA-256",
             f"{n} bản ghi → {n} nút lá · lá #0 = {rut(levels[0][0])}", kq["ms_bam_la"], canh="iot-gw"),
        buoc("gw", "Dựng cây Merkle (ghép cặp và băm dần lên)",
             f"{kq['so_tang']} tầng ({' → '.join(str(len(t)) for t in levels)} nút) · Merkle Root = {rut(kq['root'])}",
             kq["ms_dung_cay"]),
        buoc("bc", "Ghi Merkle Root lên Hyperledger Fabric",
             f"RegisterRoot(\"{record_id}\") — chờ giao dịch được commit vào sổ cái"
             if kq["ok"] else "Giao dịch thất bại — kiểm tra mạng Fabric đã bật chưa",
             kq["ms_ghi_chain"], tt="ok" if kq["ok"] else "bad", canh="gw-bc"),
    ]
    if not kq["ok"]:
        return jsonify({"ok": False, "error": "Không ghi được Merkle Root lên blockchain", "log": kq["log"][-1500:], "luong": luong})

    _luu_lo(record_id, blocks)
    luong.append(buoc("kho", "Lưu dữ liệu gốc vào kho",
                      f"data_store/{record_id}.json · Gateway giữ các tầng hash của cây để truy vết sau này", canh="gw-kho"))

    ev = luu_vet.ghi_su_kien(luu_vet.HANH_DONG_DANG_KY, record_id, luu_vet.KET_QUA_DA_DANG_KY,
                             f"Đăng ký {n} bản ghi, Merkle Root {rut(kq['root'], 16)}",
                             {"so_ban_ghi": n, "merkle_root": kq["root"]})
    luong += _buoc_luu_vet(ev)

    return jsonify({"ok": True, "record_id": record_id, "root": kq["root"], "so_ban_ghi": n,
                    "co_dinh": co_dinh, "cay": _rut_cay(levels), "su_kien": ev.get("su_kien"), "luong": luong})


@app.route("/api/du-lieu/xem")
@json_loi
def api_xem_du_lieu():
    record_id, blocks, mtime = _lo_moi_nhat()
    if record_id is None:
        return jsonify({"ok": False, "error": "Chưa có lô dữ liệu nào — bấm \"Thu thập & đăng ký\" trước"})
    ban_ghi = []
    for i, b in enumerate(blocks):
        d = _phan_tich(b)
        ban_ghi.append({"vi_tri": i, "du_lieu": d, "tho": None if d else b.decode("utf-8", "replace"),
                        "hash_la": hash_la(b)})
    return jsonify({"ok": True, "record_id": record_id, "so_ban_ghi": len(blocks), "mtime": mtime,
                    "ban_ghi": ban_ghi,
                    "luong": [buoc("kho", "Đọc lô dữ liệu mới nhất trong kho", f"{record_id} · {len(blocks)} bản ghi")]})


@app.route("/api/du-lieu/sua", methods=["POST"])
@json_loi
def api_sua_du_lieu():
    body = request.get_json(silent=True) or {}
    try:
        vi_tri = int(body.get("vi_tri"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Vị trí phải là số nguyên (vd: 5)"})
    kq = attacker.sua_du_lieu(DATA_STORE_DIR, vi_tri, str(body.get("gia_tri_moi", "")).strip())
    luong = [
        buoc("atk", "Bên thứ ba sửa thẳng tệp trong kho dữ liệu", f"Bản ghi #{vi_tri}: {kq['mo_ta']}", tt="bad", canh="atk-kho"),
        buoc("kho", "Dữ liệu trong kho đã khác lúc đăng ký",
             "Gateway, blockchain và chuỗi lưu vết KHÔNG nhận được bất kỳ thông báo nào", tt="warn"),
    ]
    return jsonify({"ok": True, **kq, "luong": luong})


@app.route("/api/du-lieu/xac-minh")
@json_loi
def api_xac_minh():
    record_id, blocks, mtime = _lo_moi_nhat()
    if record_id is None:
        return jsonify({"ok": False, "error": "Chưa có lô dữ liệu nào — bấm \"Thu thập & đăng ký\" trước"})
    n = len(blocks)

    kq = gateway.xac_minh_du_lieu(record_id, blocks)
    luong = [buoc("kho", "Đọc dữ liệu hiện tại trong kho",
                  f"{n} bản ghi của lô {record_id} — hệ thống không biết trước dữ liệu có bị sửa hay không", canh="gw-kho")]
    if not kq["found"]:
        luong.append(buoc("bc", "Đọc Merkle Root trên blockchain", "Không đọc được — kiểm tra mạng Fabric",
                          kq.get("ms_doc_chain"), tt="bad", canh="gw-bc"))
        return jsonify({"ok": False, "error": "Không đọc được Merkle Root từ blockchain", "log": (kq.get("error") or "")[-1500:], "luong": luong})

    hop_le, sai = kq["hop_le"], kq["vi_tri_sai"] or []
    luong += [
        buoc("bc", "Đọc Merkle Root đã lưu trên blockchain", f"GetRoot(\"{record_id}\") → {rut(kq['root_da_luu'])}",
             kq["ms_doc_chain"], canh="gw-bc"),
        buoc("gw", "Băm lại và dựng lại cây từ dữ liệu hiện tại", f"Root tính lại = {rut(kq['root_hien_tai'])}",
             kq["ms_dung_lai_cay"]),
        buoc("gw", "So sánh hai Merkle Root",
             "Khớp → dữ liệu toàn vẹn" if hop_le else "Khác nhau → dữ liệu đã bị thay đổi", tt="ok" if hop_le else "bad"),
    ]

    bien_ban = None
    proof = None
    if not hop_le:
        luong.append(buoc("gw", "Truy vết bằng Merkle Proof",
                          f"Kiểm tra {n} lá, mỗi lá {kq['so_buoc_proof']} bước băm (log₂{n}) → vị trí bị thay đổi: "
                          + (", ".join(f"#{i}" for i in sai) if sai else "không xác định (thiếu snapshot)"),
                          kq["ms_truy_vet"], tt="bad"))
        moc_dau = luu_vet.lan_toan_ven_gan_nhat(record_id) or kq.get("thoi_diem_dang_ky")
        moc_cuoi = gateway.bay_gio()
        levels_goc = kq["levels_goc"] or [[]]
        bien_ban = {
            "khoang_thoi_gian": [moc_dau, moc_cuoi], "mtime": mtime,
            "chi_tiet": [{
                "vi_tri": i,
                "noi_dung_hien_tai": blocks[i].decode("utf-8", "replace") if i < n else None,
                "hash_la_dang_ky": levels_goc[0][i] if i < len(levels_goc[0]) else None,
                "hash_la_hien_tai": hash_la(blocks[i]) if i < n else None,
            } for i in sai],
        }
        if sai and sai[0] < n:
            proof = gateway.merkle_proof_mot_ban_ghi(record_id, blocks, sai[0], kq["root_da_luu"])
        mo_ta = (f"Bản ghi vị trí {', '.join(str(i) for i in sai)} bị thay đổi; xảy ra trong khoảng "
                 f"{moc_dau} – {moc_cuoi}")
        chi_tiet = {"root_tren_chain": kq["root_da_luu"], "root_tinh_lai": kq["root_hien_tai"],
                    "vi_tri_thay_doi": sai, "khoang_thoi_gian": [moc_dau, moc_cuoi],
                    "hash_la": {str(c["vi_tri"]): [c["hash_la_dang_ky"], c["hash_la_hien_tai"]] for c in bien_ban["chi_tiet"]}}
        ev = luu_vet.ghi_su_kien(luu_vet.HANH_DONG_XAC_MINH, record_id, luu_vet.KET_QUA_CO_THAY_DOI, mo_ta, chi_tiet)
    else:
        ev = luu_vet.ghi_su_kien(luu_vet.HANH_DONG_XAC_MINH, record_id, luu_vet.KET_QUA_TOAN_VEN,
                                 "Merkle Root tính lại khớp với Merkle Root trên blockchain",
                                 {"root_tren_chain": kq["root_da_luu"]})
    luong += _buoc_luu_vet(ev)

    return jsonify({
        "ok": True, "record_id": record_id, "hop_le": hop_le, "vi_tri_sai": sai, "so_la": n,
        "root_tren_chain": kq["root_da_luu"], "root_hien_tai": kq["root_hien_tai"],
        "cay_goc": _rut_cay(kq["levels_goc"]), "cay_hien_tai": _rut_cay(kq["levels_hien_tai"]),
        "bien_ban": bien_ban, "proof": proof, "su_kien": ev.get("su_kien"), "luong": luong,
    })


@app.route("/api/du-lieu/proof")
@json_loi
def api_proof():
    record_id, blocks, _ = _lo_moi_nhat()
    if record_id is None:
        return jsonify({"ok": False, "error": "Chưa có lô dữ liệu nào"})
    try:
        vi_tri = int(request.args.get("vi_tri", "0"))
    except ValueError:
        return jsonify({"ok": False, "error": "Vị trí phải là số nguyên"})

    kq = gateway.merkle_proof_mot_ban_ghi(record_id, blocks, vi_tri)
    if not kq["ok"]:
        return jsonify(kq)
    k, n = len(kq["cac_buoc"]), kq["so_la"]
    luong = [
        buoc("kho", f"Chỉ đọc bản ghi #{vi_tri}", f"Không cần đọc {n - 1} bản ghi còn lại", canh="gw-kho"),
        buoc("gw", "Băm bản ghi bằng SHA-256", f"Hash lá = {rut(kq['hash_la_hien_tai'])}"),
        buoc("bc", "Đọc Merkle Root trên blockchain", rut(kq["root_tren_chain"]), kq["ms_doc_chain"], canh="gw-bc"),
        buoc("gw", f"Ghép lần lượt với {k} hash anh em (Merkle Proof)",
             f"{k} = log₂{n} bước băm thay vì dựng lại cả cây {n} lá → root tính được {rut(kq['root_tinh_duoc'])}", kq["ms_tinh"]),
        buoc("gw", "So sánh với root trên blockchain",
             "Khớp → bản ghi này toàn vẹn" if kq["hop_le"] else "Không khớp → bản ghi này đã bị thay đổi",
             tt="ok" if kq["hop_le"] else "bad"),
    ]
    _, levels_ht = build_tree(blocks)
    levels_goc = gateway._load_snapshot(record_id)
    return jsonify({**kq, "cay_goc": _rut_cay(levels_goc), "cay_hien_tai": _rut_cay(levels_ht), "luong": luong})


# Chuỗi lưu vết chứng cứ số

@app.route("/api/luu-vet/xem")
@json_loi
def api_xem_luu_vet():
    kq = luu_vet.xem_chuoi()
    kq["ma_da_neo"] = _ma_da_neo()
    kq["luong"] = [buoc("kho", "Đọc chuỗi lưu vết trong kho", f"{len(kq['su_kien'])} sự kiện", tt="ok" if kq["ok"] else "bad", canh="kho-lv")]
    if not kq["ok"]:
        kq["ok"] = True
    return jsonify(kq)


@app.route("/api/luu-vet/sua", methods=["POST"])
@json_loi
def api_sua_luu_vet():
    body = request.get_json(silent=True) or {}
    hanh_vi = body.get("hanh_vi")
    ma = str(body.get("ma", "")).strip()
    if not ma:
        return jsonify({"ok": False, "error": "Nhập mã sự kiện (vd: EVT-0003)"})
    kq = attacker.sua_luu_vet(DATA_STORE_DIR, hanh_vi, ma, str(body.get("noi_dung") or "Toàn vẹn").strip())
    luong = [
        buoc("atk", "Bên thứ ba sửa thẳng tệp chuỗi lưu vết", kq["mo_ta"], tt="bad", canh="atk-kho"),
        buoc("kho", "Chuỗi lưu vết trong kho đã khác lúc neo", "Gateway và blockchain KHÔNG nhận được thông báo nào", tt="warn"),
    ]
    return jsonify({"ok": True, **kq, "luong": luong})


@app.route("/api/luu-vet/kiem-tra")
@json_loi
def api_kiem_tra_luu_vet():
    kq = luu_vet.kiem_tra_chuoi()
    if not kq["ok"]:
        kq["luong"] = [buoc("lv", "Kiểm tra chuỗi lưu vết", kq["error"], tt="bad")]
        return jsonify(kq)

    dem = {"SỬA": 0, "XÓA": 0, "CHÈN": 0}
    for s in kq["sai_lech"]:
        dem[s["loai"]] += 1
    cd = kq["co_dien"]
    luong = [
        buoc("kho", "Đọc chuỗi lưu vết hiện tại trong kho", f"{kq['so_su_kien_hien_tai']} sự kiện", canh="kho-lv"),
        buoc("bc", "Đọc 2 root đã neo trên blockchain",
             f"SMT {kq['anchor_id']} → {rut(kq['root_tren_chain'])} · cổ điển "
             + (f"{cd['anchor_id']} → {rut(cd['root_tren_chain'])}" if cd["tren_chain"] else "(không có trên sổ cái)"),
             kq["ms_doc_chain"], canh="lv-bc"),
    ]
    if not kq["trang_thai_khop_chain"]:
        luong.append(buoc("lv", "Cảnh báo: trạng thái Gateway không khớp blockchain",
                          "Hash lá Gateway đang giữ không tạo ra đúng root đã neo", tt="warn"))
    luong += [
        buoc("lv", "Sparse Merkle Tree: dựng lại cây từ chuỗi hiện tại và so root",
             f"Khóa = mã sự kiện · độ sâu 256 · root {rut(kq['root_hien_tai'])} "
             + ("= root trên blockchain" if kq["hop_le"] else "≠ root trên blockchain"),
             kq["ms_dung_cay"], tt="ok" if kq["hop_le"] else "bad"),
        buoc("lv", "Merkle Tree cổ điển: dựng lại cây từ chuỗi hiện tại và so root",
             f"Lá theo thứ tự ghi · root {rut(cd['root_hien_tai'])} "
             + ("= root trên blockchain" if cd["hop_le"] else "≠ root trên blockchain"),
             cd["ms"], tt="ok" if cd["hop_le"] else "bad"),
    ]
    if not kq["hop_le"]:
        luong.append(buoc("lv", "Sparse Merkle Tree truy vết theo mã sự kiện (proof thành viên / không thành viên)",
                          f"{dem['SỬA']} sự kiện bị sửa · {dem['XÓA']} bị xóa · {dem['CHÈN']} bị chèn",
                          kq["ms_truy_vet"], tt="bad"))
    if not cd["hop_le"]:
        bao_nham = sum(1 for c in cd["chi_tiet"] if c["bao_nham"])
        luong.append(buoc("lv", f"Merkle Tree cổ điển truy vết theo vị trí ({cd['so_buoc_proof']} bước proof mỗi lá)",
                          f"Lệch ở vị trí {', '.join('#' + str(i) for i in cd['vi_tri_sai'])}"
                          + (f" · {bao_nham} vị trí báo nhầm do bị dịch chỗ" if bao_nham else "")
                          + " · không phân biệt được sửa / xóa / chèn", tt="bad"))
    kq["luong"] = luong
    kq["dem"] = dem
    kq["ma_da_neo"] = _ma_da_neo()
    kq["chuoi_hien_tai"] = _chuoi_hien_tai()
    return jsonify(kq)


# Dữ liệu trên blockchain

@app.route("/api/blockchain")
@json_loi
def api_blockchain():
    kq = gateway.xem_toan_bo_blockchain()
    kq["luong"] = [buoc("bc", "Truy vấn GetAllRoots trực tiếp trên peer",
                        f"{kq.get('so_luong_ban_ghi', 0)} bản ghi trên sổ cái" if kq["found"] else "Không kết nối được Fabric",
                        kq["ms"], tt="ok" if kq["found"] else "bad")]
    return jsonify(kq)


@app.route("/api/blockchain/thu-ghi-de", methods=["POST"])
@json_loi
def api_thu_ghi_de():
    ds_kq = gateway.xem_toan_bo_blockchain()
    if not ds_kq["found"]:
        return jsonify({"ok": False, "error": "Không đọc được sổ cái — mạng Fabric đã bật chưa?", "log": (ds_kq.get("error") or "")[-1500:]})
    ds = ds_kq.get("danh_sach") or []
    if not ds:
        return jsonify({"ok": False, "error": "Sổ cái chưa có Merkle Root nào — hãy thu thập dữ liệu ở mục 01 trước"})
    ung_vien = [r for r in ds if str(r.get("id", "")).startswith("iot-")] or ds
    muc_tieu = max(ung_vien, key=lambda r: (str(r.get("timestamp", "")), str(r.get("id", ""))))
    ma, root_that = muc_tieu["id"], muc_tieu["root"]
    root_gia = hashlib.sha256(f"root-gia-mao-{datetime.now().isoformat()}".encode()).hexdigest()

    kq = gateway.ghi_root(ma, root_gia, int(muc_tieu.get("recordCount") or 0))
    thong_bao = _rut_loi_chaincode(kq["log"])

    bi_tu_choi = (not kq["ok"]) and ("đã được đăng ký" in thong_bao or "ghi đè" in thong_bao or f"ID '{ma}'" in thong_bao)
    if not kq["ok"] and not bi_tu_choi:
        return jsonify({"ok": False, "error": "Không gửi được giao dịch tới Hyperledger Fabric", "log": (kq["log"] or "")[-1500:]})

    doc_lai = gateway.doc_root(ma)
    root_sau = doc_lai["record"]["root"] if doc_lai["found"] else None
    nguyen_ven = root_sau == root_that
    luong = [
        buoc("atk", "Bên thứ ba gửi giao dịch ghi đè Merkle Root",
             f"{ma}: root giả {rut(root_gia)} thay cho {rut(root_that)} · ký bằng chính tài khoản Admin của Org1", tt="bad"),
        buoc("bc", "Chaincode từ chối ghi đè" if bi_tu_choi else "Giao dịch ghi đè KHÔNG bị từ chối",
             thong_bao[:200], kq["ms"], tt="ok" if bi_tu_choi else "bad"),
        buoc("bc", "Đọc lại Merkle Root trên sổ cái",
             f"GetRoot(\"{ma}\") → {rut(root_sau)} — " + ("không đổi" if nguyen_ven else "ĐÃ ĐỔI"),
             doc_lai["ms"], tt="ok" if nguyen_ven else "bad"),
    ]
    return jsonify({"ok": True, "ma": ma, "root_that": root_that, "root_gia": root_gia, "root_sau": root_sau,
                    "bi_tu_choi": bi_tu_choi, "nguyen_ven": nguyen_ven, "thong_bao": thong_bao,
                    "thoi_diem_niem_phong": muc_tieu.get("timestamp"), "luong": luong})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
