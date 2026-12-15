package main

import (
	"encoding/json"
	"fmt"

	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

// SmartContract cung cấp các hàm quản lý Merkle Root trên ledger.
type SmartContract struct {
	contractapi.Contract
}

// MerkleRootRecord là dữ liệu lưu trên ledger cho mỗi lần đăng ký root.
//
// ID:          định danh duy nhất của bản ghi, ví dụ "iot-20261006-140301-123"
//              (1 lô dữ liệu IoT) hoặc "luu-vet-20261006-140000-0005" (root của
//              chuỗi lưu vết sau sự kiện thứ 5). Dùng chung 1 struct vì bản chất
//              đều là "neo 1 Merkle Root gắn với 1 ID".
// Root:        giá trị Merkle Root (chuỗi hex, tính ở Gateway).
// Timestamp:   thời điểm ghi nhận, do Gateway truyền vào (không dùng thời gian
//              hệ thống của peer để tránh sai lệch giữa các node).
// RecordCount: số bản ghi/sự kiện đã dùng để tính root này.
type MerkleRootRecord struct {
	ID          string `json:"id"`
	Root        string `json:"root"`
	Timestamp   string `json:"timestamp"`
	RecordCount int    `json:"recordCount"`
}

// RegisterRoot ghi 1 Merkle Root mới lên ledger, gắn với 1 ID duy nhất.
// Trả về lỗi nếu ID đã tồn tại — Merkle Root một khi đã ghi thì không được
// phép ghi đè, đúng nguyên tắc bất biến (immutable) của bằng chứng.
func (s *SmartContract) RegisterRoot(ctx contractapi.TransactionContextInterface, id string, root string, timestamp string, recordCount int) error {
	exists, err := s.RootExists(ctx, id)
	if err != nil {
		return err
	}
	if exists {
		return fmt.Errorf("ID '%s' đã được đăng ký trước đó — không được phép ghi đè Merkle Root", id)
	}

	record := MerkleRootRecord{
		ID:          id,
		Root:        root,
		Timestamp:   timestamp,
		RecordCount: recordCount,
	}

	recordJSON, err := json.Marshal(record)
	if err != nil {
		return fmt.Errorf("lỗi chuyển đổi dữ liệu sang JSON: %v", err)
	}

	return ctx.GetStub().PutState(id, recordJSON)
}

// GetRoot đọc lại thông tin Merkle Root đã đăng ký theo ID.
// Gateway gọi hàm này khi cần xác minh: lấy root đã lưu để so sánh với
// root tính lại từ dữ liệu hiện tại.
func (s *SmartContract) GetRoot(ctx contractapi.TransactionContextInterface, id string) (*MerkleRootRecord, error) {
	recordJSON, err := ctx.GetStub().GetState(id)
	if err != nil {
		return nil, fmt.Errorf("lỗi đọc dữ liệu từ ledger: %v", err)
	}
	if recordJSON == nil {
		return nil, fmt.Errorf("không tìm thấy Merkle Root nào ứng với ID '%s'", id)
	}

	var record MerkleRootRecord
	err = json.Unmarshal(recordJSON, &record)
	if err != nil {
		return nil, err
	}

	return &record, nil
}

// RootExists kiểm tra 1 ID đã được đăng ký root hay chưa.
func (s *SmartContract) RootExists(ctx contractapi.TransactionContextInterface, id string) (bool, error) {
	recordJSON, err := ctx.GetStub().GetState(id)
	if err != nil {
		return false, fmt.Errorf("lỗi đọc dữ liệu từ ledger: %v", err)
	}
	return recordJSON != nil, nil
}

// GetAllRoots trả về toàn bộ Merkle Root đã đăng ký — hữu ích cho việc
// xem trực tiếp dữ liệu đang nằm trên sổ cái.
func (s *SmartContract) GetAllRoots(ctx contractapi.TransactionContextInterface) ([]*MerkleRootRecord, error) {
	resultsIterator, err := ctx.GetStub().GetStateByRange("", "")
	if err != nil {
		return nil, err
	}
	defer resultsIterator.Close()

	var records []*MerkleRootRecord
	for resultsIterator.HasNext() {
		queryResponse, err := resultsIterator.Next()
		if err != nil {
			return nil, err
		}

		var record MerkleRootRecord
		err = json.Unmarshal(queryResponse.Value, &record)
		if err != nil {
			return nil, err
		}
		records = append(records, &record)
	}

	return records, nil
}
