# Merkle Tree trong xác thực toàn vẹn dữ liệu và điều tra số

**Nghiên cứu và ứng dụng cấu trúc dữ liệu Merkle Tree trong xác thực toàn vẹn dữ liệu và điều tra số**.

Hệ thống thu thập dữ liệu cảm biến IoT theo lô, dựng Merkle Tree và lưu Merkle Root lên Hyperledger Fabric. Khi dữ liệu trong kho bị sửa, hệ thống phát hiện được thay đổi và chỉ ra đúng bản ghi, đúng thiết bị bị sửa bằng Merkle Proof. Mọi thao tác được ghi vào chuỗi lưu vết chứng cứ; Sparse Merkle Tree phân biệt được sự kiện bị **sửa**, **xóa** hay **chèn**.

## Tính năng

- Băm từng bản ghi bằng SHA-256, dựng Merkle Tree, chỉ đưa 32 byte Merkle Root lên sổ cái cho mỗi lô.
- Xác minh toàn vẹn: dựng lại cây từ dữ liệu hiện tại và so với Root trên blockchain.
- Định vị bản ghi và thiết bị bị sửa bằng Merkle Proof (log₂n hash cho mỗi bản ghi).
- Chuỗi lưu vết chứng cứ số dùng Sparse Merkle Tree độ sâu 256, có proof thành viên và proof không thành viên.
- Chaincode Go không cho ghi đè Merkle Root đã đăng ký.
- Giao diện web hiển thị luồng hoạt động từng bước kèm thời gian đo thực tế.
- Luồng Node-RED để điều phối, giám sát tự động 60 giây và tự kiểm chứng Merkle Proof.
- Công cụ `attacker.py` mô phỏng bên thứ ba sửa thẳng vào kho, độc lập với hệ thống.

## Kiến trúc

```
Cảm biến IoT ──► Gateway (SHA-256, Merkle Tree) ──► Hyperledger Fabric (chaincode merkleroot)
                     │                                        ▲
                     ├──► Kho dữ liệu (dữ liệu gốc)           │
                     └──► Chuỗi lưu vết (Sparse Merkle Tree) ─┘ neo 2 root

Bên thứ ba ──► sửa thẳng Kho dữ liệu (hệ thống không được báo trước)
```

## Công nghệ

| Thành phần | Công nghệ |
| --- | --- |
| Gateway, web | Python 3, Flask |
| Blockchain | Hyperledger Fabric 2.5 (test-network: 2 tổ chức, 1 orderer Raft, kênh `merklechannel`) |
| Chaincode | Go, `fabric-contract-api-go` |
| Điều phối IoT | Node-RED |
| Giao diện | HTML, CSS, JavaScript |

## Cấu trúc thư mục

```
merkle_app/
├── core/
│   ├── merkle_tree.py           Merkle Tree cổ điển: dựng cây, Merkle Proof
│   └── sparse_merkle_tree.py    Sparse Merkle Tree: proof thành viên / không thành viên
├── chaincode/                   Chaincode Go: RegisterRoot, GetRoot, RootExists, GetAllRoots
├── templates/index.html         Giao diện web
├── app.py                       API web và điều phối các bước
├── gateway.py                   Kết nối Hyperledger Fabric, đăng ký và xác minh lô dữ liệu
├── chain_of_custody.py          Chuỗi lưu vết: ghi sự kiện, neo root, kiểm tra sửa/xóa/chèn
├── iot_simulator.py             Nguồn dữ liệu cảm biến mô phỏng
├── du_lieu_mau_cam_bien.json    Bộ dữ liệu mẫu cố định: 4 cảm biến × 4 lần đo = 16 bản ghi
├── attacker.py                  Mô phỏng can thiệp trái phép, độc lập với hệ thống
├── doc_so_cai.sh                Đọc sổ cái trực tiếp bằng lệnh peer
└── node-red-flow.json           Luồng Node-RED
```

Khi chạy, hệ thống tự sinh `data_store/` (dữ liệu gốc, chuỗi lưu vết), `snapshots/` (các tầng hash của cây) và `nhat_ky_tan_cong.jsonl` (nhật ký của `attacker.py`). Các mục này không được đưa lên repo.

## Cài đặt (làm một lần)

Yêu cầu: Linux (Kali, Debian hoặc Ubuntu), Docker, Docker Compose, Go, jq, Python 3 với Flask, Node.js và Node-RED nếu dùng luồng Node-RED.

**1. Cài công cụ**

```bash
curl -fsSL https://get.docker.com -o get-docker.sh && sudo sh get-docker.sh
sudo usermod -aG docker $USER && newgrp docker
sudo apt install jq python3-flask -y
```

Cài Go từ https://go.dev/dl/ rồi thêm `/usr/local/go/bin` vào `PATH`. Nếu `docker compose version` báo lỗi, cài thêm plugin Docker Compose.

**2. Tải Hyperledger Fabric và dựng mạng**

```bash
mkdir -p ~/hyperledger && cd ~/hyperledger
curl -sSLO https://raw.githubusercontent.com/hyperledger/fabric/main/scripts/install-fabric.sh
chmod +x install-fabric.sh && ./install-fabric.sh docker samples binary
cd ~/hyperledger/fabric-samples/test-network
./network.sh up createChannel -c merklechannel
```

**3. Triển khai chaincode**

```bash
mkdir -p ~/hyperledger/fabric-samples/merkle-chaincode
cp <thư mục merkle_app>/chaincode/* ~/hyperledger/fabric-samples/merkle-chaincode/
cd ~/hyperledger/fabric-samples/merkle-chaincode && GO111MODULE=on go mod tidy
cd ~/hyperledger/fabric-samples/test-network
./network.sh deployCC -ccn merkleroot -ccp ../merkle-chaincode -ccl go -c merklechannel
```

Thành công khi thấy dòng `Committed chaincode definition for chaincode 'merkleroot' on channel 'merklechannel'`.

Nếu Fabric không nằm ở `~/hyperledger/fabric-samples`, sửa `FABRIC_SAMPLES_DIR` ở đầu `gateway.py`.

## Chạy

**1. Bật mạng Fabric** (sau mỗi lần khởi động lại máy)

```bash
cd ~/hyperledger/fabric-samples/test-network
./network.sh up createChannel -c merklechannel
docker ps
```

Thông báo "channel already exists" là bình thường. Các container `orderer.example.com`, `peer0.org1.example.com`, `peer0.org2.example.com` phải ở trạng thái `Up`. Không chạy `./network.sh down` nếu muốn giữ sổ cái.

**2. Chạy web**

```bash
cd <thư mục merkle_app>
python3 app.py
```

Mở http://127.0.0.1:5000. Góc phải trên cùng hiện "Hyperledger Fabric: đã kết nối" là sẵn sàng. Web lắng nghe trên mọi giao diện mạng ở cổng 5000, nên máy khác cùng mạng LAN truy cập được qua `http://<IP máy chạy>:5000`.

Kiểm tra kết nối Fabric không cần web: `python3 gateway.py`.

**3. Node-RED (tùy chọn)**

```bash
node-red
```

Mở http://127.0.0.1:1880, vào menu ☰ → Import → chọn `node-red-flow.json` → Import → Deploy. Các nút đọc sổ cái trong tab 03 gọi `$HOME/Documents/khoa_luan_cu_nhan/merkle_app/doc_so_cai.sh`; nếu đặt dự án ở chỗ khác, sửa đường dẫn này trong hai nút exec.

## Kịch bản demo

**Mục 01 — Xác thực toàn vẹn dữ liệu**

1. Tích "Dùng bộ dữ liệu mẫu cố định", bấm **Thu thập & đăng ký lên blockchain**. Merkle Root của bộ mẫu là `cb57f00618…`.
2. Bấm **Xác minh toàn vẹn**: hai Root khớp.
3. Nhập vị trí `6`, giá trị `12`, bấm **Sửa bản ghi** (dùng dấu chấm cho số thập phân).
4. Bấm **Xác minh toàn vẹn**: Root tính lại khác Root trên sổ cái, Merkle Proof chỉ ra bản ghi #6 (sensor-01, lần đo lúc 08:30).
5. Nhập `3`, bấm **Merkle Proof**: bản ghi #3 vẫn được chứng minh nguyên vẹn bằng 4 hash.

**Mục 02 — Chuỗi lưu vết chứng cứ số** (cần làm Mục 01 trước để có sự kiện)

1. Bấm **Xem chuỗi lưu vết**.
2. Sửa `EVT-0003` thành `Toàn vẹn`, xóa `EVT-0001`, chèn `EVT-0002b` với kết quả `Toàn vẹn`.
3. Bấm **Kiểm tra toàn vẹn chuỗi lưu vết**: Sparse Merkle Tree chỉ ra 1 sự kiện bị sửa, 1 bị xóa, 1 bị chèn; Merkle Tree cổ điển chỉ biết vị trí lệch và báo nhầm do dịch chỗ.

**Mục 03 — Dữ liệu trên blockchain**

1. Bấm **Đọc toàn bộ dữ liệu trên blockchain** để xem các Root đang nằm trên sổ cái.
2. Bấm **Thử ghi đè Merkle Root**: chaincode từ chối, Root đọc lại không đổi.

## Mô phỏng can thiệp từ terminal

`attacker.py` chạy độc lập, có thể dùng ở terminal khác trong lúc web đang mở:

```bash
python3 attacker.py du-lieu 6 12
python3 attacker.py luu-vet sua EVT-0003 "Toàn vẹn"
python3 attacker.py luu-vet xoa EVT-0001
python3 attacker.py luu-vet chen EVT-0002b "Toàn vẹn"
python3 attacker.py --data-dir /duong/dan/data_store du-lieu 6 12
```

## Làm lại từ đầu

Chỉ xóa dữ liệu ứng dụng, giữ sổ cái (các Root cũ vẫn nằm trên blockchain):

```bash
rm -rf data_store snapshots nhat_ky_tan_cong.jsonl
```

Xóa sạch cả sổ cái:

```bash
cd ~/hyperledger/fabric-samples/test-network
./network.sh down
./network.sh up createChannel -c merklechannel
./network.sh deployCC -ccn merkleroot -ccp ../merkle-chaincode -ccl go -c merklechannel
```

Sau đó xóa luôn `data_store`, `snapshots` trong thư mục dự án, vì dữ liệu cũ không còn Root tương ứng trên sổ cái.

## Giới hạn

- Mạng Fabric chạy trên một máy với một orderer, chưa thể hiện tính độc lập giữa các tổ chức và chưa chịu được lỗi nút.
- Dữ liệu từ bộ mô phỏng; thiết bị chưa ký số, Gateway được giả định trung thực tại thời điểm băm.
- Merkle Tree cổ điển chưa theo đủ RFC 6962: chưa tách miền lá và nút trong, còn nhân đôi nút lẻ.
- Chưa có dấu thời gian độc lập (RFC 3161) và proof nhất quán.
- Gateway gọi Fabric qua lệnh `peer`, chưa dùng Fabric Gateway SDK.

## Người thực hiện

- Nguyễn Chánh Tín


## Giấy phép

Phát hành theo giấy phép MIT — xem tệp [LICENSE](LICENSE). Bạn được tự do sử dụng, sửa đổi và phân phối lại mã nguồn, với điều kiện giữ nguyên thông tin bản quyền của nhóm tác giả.

© 2026 Nguyễn Chánh Tín — Trường Đại học Công Thương TP.HCM (HUIT).
