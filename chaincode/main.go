package main

import (
	"log"

	"github.com/hyperledger/fabric-contract-api-go/contractapi"
)

func main() {
	merkleRootChaincode, err := contractapi.NewChaincode(&SmartContract{})
	if err != nil {
		log.Panicf("Lỗi khi tạo chaincode Merkle Root: %v", err)
	}

	if err := merkleRootChaincode.Start(); err != nil {
		log.Panicf("Lỗi khi khởi động chaincode Merkle Root: %v", err)
	}
}
