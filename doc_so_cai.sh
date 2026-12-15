FS="$HOME/hyperledger/fabric-samples"
ORG="$FS/test-network/organizations"

export FABRIC_CFG_PATH="$FS/config"
export CORE_PEER_TLS_ENABLED=true
export CORE_PEER_LOCALMSPID=Org1MSP
export CORE_PEER_TLS_ROOTCERT_FILE="$ORG/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt"
export CORE_PEER_MSPCONFIGPATH="$ORG/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp"
export CORE_PEER_ADDRESS=localhost:7051

if [ -n "$1" ]; then
    case "$1" in
        *[!A-Za-z0-9._-]*) echo "Mã không hợp lệ: $1" >&2; exit 2 ;;
    esac
    ARGS="{\"function\":\"GetRoot\",\"Args\":[\"$1\"]}"
else
    ARGS='{"function":"GetAllRoots","Args":[]}'
fi

exec "$FS/bin/peer" chaincode query -C merklechannel -n merkleroot -c "$ARGS"
