import os
import json
import subprocess
from datetime import datetime
from time import perf_counter
from typing import List, Optional, Tuple

from core.merkle_tree import (
    hash_la, build_tree, build_tree_tu_hash_la, generate_proof, verify_proof, _hash_pair,
)

HOME = os.path.expanduser("~")
FABRIC_SAMPLES_DIR = os.path.join(HOME, "hyperledger", "fabric-samples")
TEST_NETWORK_DIR = os.path.join(FABRIC_SAMPLES_DIR, "test-network")
PEER_BINARY = os.path.join(FABRIC_SAMPLES_DIR, "bin", "peer")
FABRIC_CFG_PATH = os.path.join(FABRIC_SAMPLES_DIR, "config")

CHANNEL_NAME = "merklechannel"
CHAINCODE_NAME = "merkleroot"

SNAPSHOT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots")


def _ms(t0: float) -> float:
    return round((perf_counter() - t0) * 1000, 2)


def bay_gio() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# Giao tiếp với Hyperledger Fabric
def _org1_paths():
    org_dir = os.path.join(TEST_NETWORK_DIR, "organizations")
    return {
        "tls_rootcert": os.path.join(org_dir, "peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"),
        "msp_config": os.path.join(org_dir, "peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp"),
        "org2_tls": os.path.join(org_dir, "peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt"),
        "orderer_ca": os.path.join(org_dir, "ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem"),
    }


def _build_env() -> dict:
    paths = _org1_paths()
    env = os.environ.copy()
    env["FABRIC_CFG_PATH"] = FABRIC_CFG_PATH
    env["CORE_PEER_TLS_ENABLED"] = "true"
    env["CORE_PEER_LOCALMSPID"] = "Org1MSP"
    env["CORE_PEER_TLS_ROOTCERT_FILE"] = paths["tls_rootcert"]
    env["CORE_PEER_MSPCONFIGPATH"] = paths["msp_config"]
    env["CORE_PEER_ADDRESS"] = "localhost:7051"
    return env


def _chay_peer(cmd: List[str]) -> Tuple[int, str, str]:
    try:
        r = subprocess.run(cmd, env=_build_env(), cwd=TEST_NETWORK_DIR,
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout or "", r.stderr or ""
    except FileNotFoundError:
        return 127, "", f"Không tìm thấy lệnh peer hoặc thư mục Fabric ({PEER_BINARY})"
    except subprocess.TimeoutExpired:
        return 124, "", "Quá thời gian chờ phản hồi từ Hyperledger Fabric (60s)"


def _invoke_register_root(record_id: str, root: str, timestamp: str, record_count: int) -> Tuple[bool, str]:
    paths = _org1_paths()
    args_json = json.dumps({
        "function": "RegisterRoot",
        "Args": [record_id, root, timestamp, str(record_count)],
    })
    cmd = [
        PEER_BINARY, "chaincode", "invoke",
        "-o", "localhost:7050",
        "--ordererTLSHostnameOverride", "orderer.example.com",
        "--tls", "--cafile", paths["orderer_ca"],
        "-C", CHANNEL_NAME, "-n", CHAINCODE_NAME,
        "--peerAddresses", "localhost:7051", "--tlsRootCertFiles", paths["tls_rootcert"],
        "--peerAddresses", "localhost:9051", "--tlsRootCertFiles", paths["org2_tls"],
        "--waitForEvent", "--waitForEventTimeout", "30s",
        "-c", args_json,
    ]
    code, out, err = _chay_peer(cmd)
    return code == 0, out + err


def _query_get_root(record_id: str) -> Tuple[Optional[dict], str]:
    """Gọi GetRoot — đọc Merkle Root đã lưu theo ID."""
    args_json = json.dumps({"function": "GetRoot", "Args": [record_id]})
    code, out, err = _chay_peer([PEER_BINARY, "chaincode", "query", "-C", CHANNEL_NAME,
                                 "-n", CHAINCODE_NAME, "-c", args_json])
    if code != 0:
        return None, err
    try:
        return json.loads(out), ""
    except json.JSONDecodeError:
        return None, f"Không đọc được JSON trả về: {out!r}"


def _query_get_all_roots() -> Tuple[Optional[list], str]:
    args_json = json.dumps({"function": "GetAllRoots", "Args": []})
    code, out, err = _chay_peer([PEER_BINARY, "chaincode", "query", "-C", CHANNEL_NAME,
                                 "-n", CHAINCODE_NAME, "-c", args_json])
    if code != 0:
        return None, err
    try:
        return (json.loads(out) if out.strip() else []), ""
    except json.JSONDecodeError:
        return None, f"Không đọc được JSON trả về: {out!r}"


# Hàm dùng chung cho dữ liệu và chuỗi lưu vết

def ghi_root(record_id: str, root: str, so_luong: int) -> dict:
    """Ghi 1 Merkle Root lên blockchain. Trả về {ok, log, timestamp, ms}."""
    t0 = perf_counter()
    timestamp = bay_gio()
    ok, log = _invoke_register_root(record_id, root, timestamp, so_luong)
    return {"ok": ok, "log": log, "timestamp": timestamp, "ms": _ms(t0)}


def doc_root(record_id: str) -> dict:
    """Đọc Merkle Root đã lưu. Trả về {found, record, error, ms}."""
    t0 = perf_counter()
    record, err = _query_get_root(record_id)
    return {"found": record is not None, "record": record, "error": err, "ms": _ms(t0)}


def xem_toan_bo_blockchain() -> dict:
    """Đọc toàn bộ Merkle Root đang có trên sổ cái."""
    t0 = perf_counter()
    records, err = _query_get_all_roots()
    if records is None:
        return {"found": False, "error": err, "ms": _ms(t0)}
    return {"found": True, "so_luong_ban_ghi": len(records), "danh_sach": records, "ms": _ms(t0)}


# Snapshot cây (chỉ chứa giá trị băm)

def _snapshot_path(record_id: str) -> str:
    os.makedirs(SNAPSHOT_DIR, exist_ok=True)
    return os.path.join(SNAPSHOT_DIR, f"{record_id}.json")


def _save_snapshot(record_id: str, all_levels: List[List[str]]) -> None:
    with open(_snapshot_path(record_id), "w") as f:
        json.dump({"all_levels": all_levels}, f)


def _load_snapshot(record_id: str) -> Optional[List[List[str]]]:
    path = _snapshot_path(record_id)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)["all_levels"]


# Xác thực toàn vẹn một lô dữ liệu
def dang_ky_du_lieu(record_id: str, data_blocks: List[bytes]) -> dict:
    t0 = perf_counter()
    leaf_hashes = [hash_la(b) for b in data_blocks]
    ms_bam_la = _ms(t0)

    t1 = perf_counter()
    root, all_levels = build_tree_tu_hash_la(leaf_hashes)
    ms_dung_cay = _ms(t1)

    kq = ghi_root(record_id, root, len(data_blocks))
    if kq["ok"]:
        _save_snapshot(record_id, all_levels)

    return {
        "ok": kq["ok"], "root": root, "log": kq["log"], "timestamp": kq["timestamp"],
        "levels": all_levels, "so_la": len(data_blocks), "so_tang": len(all_levels),
        "ms_bam_la": ms_bam_la, "ms_dung_cay": ms_dung_cay, "ms_ghi_chain": kq["ms"],
    }


def xac_minh_du_lieu(record_id: str, data_blocks_hien_tai: List[bytes]) -> dict:
    kq_chain = doc_root(record_id)
    if not kq_chain["found"]:
        return {"found": False, "error": kq_chain["error"], "ms_doc_chain": kq_chain["ms"]}

    record = kq_chain["record"]
    root_da_luu = record["root"]

    t0 = perf_counter()
    root_hien_tai, levels_hien_tai = build_tree(data_blocks_hien_tai)
    ms_dung_lai_cay = _ms(t0)

    levels_goc = _load_snapshot(record_id)
    ket_qua = {
        "found": True, "hop_le": root_hien_tai == root_da_luu,
        "root_da_luu": root_da_luu, "root_hien_tai": root_hien_tai,
        "vi_tri_sai": [], "levels_goc": levels_goc, "levels_hien_tai": levels_hien_tai,
        "thoi_diem_dang_ky": record.get("timestamp"),
        "ms_doc_chain": kq_chain["ms"], "ms_dung_lai_cay": ms_dung_lai_cay,
        "ms_truy_vet": 0.0, "so_buoc_proof": 0,
    }
    if ket_qua["hop_le"]:
        return ket_qua

    # Merkle Root khác nhau: truy vết bằng Merkle Proof
    if levels_goc is None:
        ket_qua["vi_tri_sai"] = None
        return ket_qua

    t1 = perf_counter()
    vi_tri_sai = []
    so_la_goc = len(levels_goc[0])
    for i in range(min(so_la_goc, len(data_blocks_hien_tai))):
        proof = generate_proof(levels_goc, i)
        if not verify_proof(data_blocks_hien_tai[i], proof, root_da_luu):
            vi_tri_sai.append(i)
    # số bản ghi thay đổi cũng là sai lệch
    vi_tri_sai += list(range(min(so_la_goc, len(data_blocks_hien_tai)), max(so_la_goc, len(data_blocks_hien_tai))))

    ket_qua["vi_tri_sai"] = vi_tri_sai
    ket_qua["ms_truy_vet"] = _ms(t1)
    ket_qua["so_buoc_proof"] = len(levels_goc) - 1
    return ket_qua


def merkle_proof_mot_ban_ghi(record_id: str, data_blocks_hien_tai: List[bytes], vi_tri: int,
                             root_tren_chain: Optional[str] = None) -> dict:
    levels_goc = _load_snapshot(record_id)
    if levels_goc is None:
        return {"ok": False, "error": "Không có snapshot cây của lô này"}
    if not (0 <= vi_tri < len(levels_goc[0])) or vi_tri >= len(data_blocks_hien_tai):
        return {"ok": False, "error": f"Vị trí {vi_tri} không hợp lệ"}

    if root_tren_chain is None:
        kq_chain = doc_root(record_id)
        if not kq_chain["found"]:
            return {"ok": False, "error": kq_chain["error"]}
        root_chain, ms_doc_chain = kq_chain["record"]["root"], kq_chain["ms"]
    else:
        root_chain, ms_doc_chain = root_tren_chain, 0.0

    t0 = perf_counter()
    proof = generate_proof(levels_goc, vi_tri)
    h = hash_la(data_blocks_hien_tai[vi_tri])
    cac_buoc = []
    chi_so = vi_tri
    for tang, (huong, anh_em) in enumerate(proof):
        truoc = h
        h = _hash_pair(h, anh_em) if huong == "right" else _hash_pair(anh_em, h)
        cac_buoc.append({
            "tang": tang, "anh_em_ben": "phải" if huong == "right" else "trái",
            "vi_tri_anh_em": chi_so + 1 if huong == "right" else chi_so - 1,
            "hash_dang_xet": truoc, "hash_anh_em": anh_em, "ket_qua": h,
        })
        chi_so //= 2
    ms_tinh = _ms(t0)

    return {
        "ok": True, "vi_tri": vi_tri, "so_la": len(levels_goc[0]),
        "hash_la_hien_tai": hash_la(data_blocks_hien_tai[vi_tri]),
        "hash_la_luc_dang_ky": levels_goc[0][vi_tri],
        "cac_buoc": cac_buoc, "root_tinh_duoc": h, "root_tren_chain": root_chain,
        "hop_le": h == root_chain, "ms_doc_chain": ms_doc_chain, "ms_tinh": ms_tinh,
    }


# Kiểm tra kết nối
if __name__ == "__main__":
    kq = xem_toan_bo_blockchain()
    if kq["found"]:
        print(f"Kết nối Hyperledger Fabric OK — đang có {kq['so_luong_ban_ghi']} bản ghi trên ledger ({kq['ms']} ms).")
    else:
        print("KHÔNG kết nối được Hyperledger Fabric. Chi tiết:")
        print(kq["error"])
