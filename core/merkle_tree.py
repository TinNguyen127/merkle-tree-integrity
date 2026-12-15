import hashlib
from typing import List, Tuple

# Băm dữ liệu bằng SHA-256, trả về chuỗi hex
def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

# Băm 1 khối dữ liệu gốc để tạo nút lá
def _hash_leaf(data: bytes) -> str:
    return _sha256(data)

# Giá trị băm lá của một bản ghi
def hash_la(data: bytes) -> str:
    return _hash_leaf(data)


def _hash_pair(left: str, right: str) -> str:
    combined = bytes.fromhex(left) + bytes.fromhex(right)
    return _sha256(combined)


def build_tree(blocks: List[bytes]) -> Tuple[str, List[List[str]]]:
    if not blocks:
        raise ValueError("Danh sách dữ liệu (blocks) không được rỗng")

    return build_tree_tu_hash_la([_hash_leaf(b) for b in blocks])


def build_tree_tu_hash_la(leaf_hashes: List[str]) -> Tuple[str, List[List[str]]]:
    if not leaf_hashes:
        raise ValueError("Danh sách hash lá không được rỗng")

    current_level = list(leaf_hashes)
    all_levels = [current_level]

    # ghép cặp và băm lên tầng trên đến khi còn một nút
    while len(current_level) > 1:
        next_level = []
        level_padded = current_level if len(current_level) % 2 == 0 else current_level + [current_level[-1]]

        for i in range(0, len(level_padded), 2):
            next_level.append(_hash_pair(level_padded[i], level_padded[i + 1]))

        all_levels.append(next_level)
        current_level = next_level

    return current_level[0], all_levels


def generate_proof(all_levels: List[List[str]], leaf_index: int) -> List[Tuple[str, str]]:
    num_leaves = len(all_levels[0])
    if leaf_index < 0 or leaf_index >= num_leaves:
        raise IndexError(f"leaf_index={leaf_index} không hợp lệ (có {num_leaves} lá)")

    proof = []
    index = leaf_index

    # đi từ tầng lá lên, không tính tầng gốc
    for level in all_levels[:-1]:
        # tầng có số nút lẻ: nút cuối là anh em của chính nó
        level_padded = level if len(level) % 2 == 0 else level + [level[-1]]

        if index % 2 == 0:
            sibling_index = index + 1
            proof.append(("right", level_padded[sibling_index]))
        else:
            sibling_index = index - 1
            proof.append(("left", level_padded[sibling_index]))

        index = index // 2

    return proof


def verify_proof(leaf_data: bytes, proof: List[Tuple[str, str]], expected_root: str) -> bool:
    current_hash = _hash_leaf(leaf_data)

    for position, sibling_hash in proof:
        if position == "right":
            current_hash = _hash_pair(current_hash, sibling_hash)
        else:
            current_hash = _hash_pair(sibling_hash, current_hash)

    return current_hash == expected_root
