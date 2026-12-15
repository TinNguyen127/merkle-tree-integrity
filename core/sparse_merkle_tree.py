import hashlib
from typing import Dict, List, Tuple

DEPTH = 256
GIA_TRI_RONG = b""


def _sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def _hash_leaf(value: bytes) -> bytes:
    return _sha256(b"leaf:" + value)


def _hash_node(left: bytes, right: bytes) -> bytes:
    return _sha256(b"node:" + left + right)


def _key_to_path(key: bytes) -> str:
    """Băm khóa bằng SHA-256, trả về chuỗi 256 bit ('0'/'1')."""
    digest = hashlib.sha256(key).digest()
    return "".join(f"{byte:08b}" for byte in digest)


# giá trị băm mặc định của cây con rỗng ở từng tầng
_default_hashes: List[bytes] = [_hash_leaf(GIA_TRI_RONG)]
for _tang in range(DEPTH):
    _h = _default_hashes[-1]
    _default_hashes.append(_hash_node(_h, _h))


def hash_la(value: bytes) -> str:
    return _hash_leaf(value).hex()


def build_tree(items: Dict[bytes, bytes]) -> Tuple[str, Dict[str, str]]:
    return build_tree_tu_hash_la({k: _hash_leaf(v).hex() for k, v in items.items()})


def build_tree_tu_hash_la(la_theo_khoa: Dict[bytes, str]) -> Tuple[str, Dict[str, str]]:
    nut: Dict[Tuple[int, str], bytes] = {}

    for key, la_hex in la_theo_khoa.items():
        nut[(0, _key_to_path(key))] = bytes.fromhex(la_hex)

    for tang in range(DEPTH):
        # gom các nút theo prefix của nút cha
        prefix_cha_can_tinh = set()
        for (t, prefix) in nut.keys():
            if t == tang:
                prefix_cha_can_tinh.add(prefix[:-1])

        for prefix_cha in prefix_cha_can_tinh:
            hash_trai = nut.get((tang, prefix_cha + "0"), _default_hashes[tang])
            hash_phai = nut.get((tang, prefix_cha + "1"), _default_hashes[tang])
            nut[(tang + 1, prefix_cha)] = _hash_node(hash_trai, hash_phai)

    root = nut.get((DEPTH, ""), _default_hashes[DEPTH])

    nut_serializable = {f"{t}:{prefix}": h.hex() for (t, prefix), h in nut.items()}
    return root.hex(), nut_serializable


def _lay_hash_nut(nut: Dict[str, str], tang: int, prefix: str) -> bytes:
    key = f"{tang}:{prefix}"
    if key in nut:
        gia_tri = nut[key]
        return bytes.fromhex(gia_tri) if isinstance(gia_tri, str) else gia_tri
    return _default_hashes[tang]


def generate_proof(nut: Dict[str, str], key: bytes) -> List[str]:
    path = _key_to_path(key)
    proof = []

    for tang in range(DEPTH):
        prefix_hien_tai = path[: DEPTH - tang]
        prefix_cha = prefix_hien_tai[:-1]
        bit_cuoi = prefix_hien_tai[-1]

        prefix_anh_em = prefix_cha + ("1" if bit_cuoi == "0" else "0")
        hash_anh_em = _lay_hash_nut(nut, tang, prefix_anh_em)
        proof.append(hash_anh_em.hex())

    return proof


def _tinh_root_tu_hash_la(key: bytes, hash_la_hien_tai: bytes, proof: List[str]) -> str:
    path = _key_to_path(key)
    hash_hien_tai = hash_la_hien_tai

    for tang in range(DEPTH):
        prefix_hien_tai = path[: DEPTH - tang]
        bit_cuoi = prefix_hien_tai[-1]
        hash_anh_em = bytes.fromhex(proof[tang])

        if bit_cuoi == "0":
            hash_hien_tai = _hash_node(hash_hien_tai, hash_anh_em)
        else:
            hash_hien_tai = _hash_node(hash_anh_em, hash_hien_tai)

    return hash_hien_tai.hex()


def _tinh_root_tu_proof(key: bytes, gia_tri_la: bytes, proof: List[str]) -> str:
    return _tinh_root_tu_hash_la(key, _hash_leaf(gia_tri_la), proof)


def verify_membership_proof(key: bytes, value: bytes, proof: List[str], expected_root: str) -> bool:
    """Xác minh: khóa `key` CÓ giá trị `value` trong cây có root đã biết."""
    return _tinh_root_tu_proof(key, value, proof) == expected_root


def verify_non_membership_proof(key: bytes, proof: List[str], expected_root: str) -> bool:
    return _tinh_root_tu_proof(key, GIA_TRI_RONG, proof) == expected_root


def verify_membership_proof_tu_hash_la(key: bytes, la_hex: str, proof: List[str], expected_root: str) -> bool:
    return _tinh_root_tu_hash_la(key, bytes.fromhex(la_hex), proof) == expected_root
