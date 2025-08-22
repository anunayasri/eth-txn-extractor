from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import pytest

from client.interface import EthereumClient
from service import EthereumService, ExportOptions


class FakeClient(EthereumClient):
    """A deterministic fake for EtherscanClient used in tests."""

    def __init__(self) -> None:
        self.latest = 200

    def get_latest_block(self) -> int:
        return self.latest

    # Each fetch_* returns only what falls inside the asked block range.
    def fetch_normal_txs(self, address: str, startblock: int, endblock: int, chunk: int):
        # One ETH transfer (value>0), one contract interaction (value=0),
        # plus a normal tx that also has token & internal activity (to test skipping CI row).
        data = [
            {
                "hash": "0xETH1",
                "timeStamp": "100",
                "from": "A",
                "to": "B",
                "value": "1000000000000000000",
                "gasUsed": "21000",
                "gasPrice": "1000000000",
                "blockNumber": "50",
            },
            {
                "hash": "0xCI1",
                "timeStamp": "110",
                "from": "A",
                "to": "CONTRACT",
                "value": "0",
                "gasUsed": "50000",
                "gasPrice": "1000000000",
                "blockNumber": "60",
            },
            {
                "hash": "0xTOK1",
                "timeStamp": "120",
                "from": "A",
                "to": "CONTRACT",
                "value": "0",
                "gasUsed": "70000",
                "gasPrice": "1000000000",
                "blockNumber": "70",
            },
        ]
        return [d for d in data if startblock <= int(d["blockNumber"]) <= endblock]

    def fetch_internal_txs(self, address: str, startblock: int, endblock: int, chunk: int):
        data = [
            {
                "hash": "0xINT1",
                "timeStamp": "130",
                "from": "POOL",
                "to": "A",
                "value": "500000000000000000",
                "blockNumber": "80",
            }
        ]
        return [d for d in data if startblock <= int(d["blockNumber"]) <= endblock]

    def fetch_erc20(self, address: str, startblock: int, endblock: int, chunk: int):
        data = [
            {
                "hash": "0xTOK1",
                "timeStamp": "120",
                "from": "CONTRACT",
                "to": "A",
                "value": "1000000",
                "tokenDecimal": "6",
                "tokenSymbol": "USDC",
                "contractAddress": "0xUSDC",
                "blockNumber": "70",
            }
        ]
        return [d for d in data if startblock <= int(d["blockNumber"]) <= endblock]

    def fetch_erc721(self, address: str, startblock: int, endblock: int, chunk: int):
        return []

    def fetch_erc1155(self, address: str, startblock: int, endblock: int, chunk: int):
        return []


@pytest.fixture
def tmp_csv(tmp_path: Path) -> Path:
    return tmp_path / "out.csv"


def read_csv(path: Path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows


def test_export_streaming_and_categorization(tmp_csv: Path):
    svc = EthereumService(FakeClient())
    opts = ExportOptions(start_block=0, end_block=150, chunk=100)
    total = svc.export_transactions("0xabc", str(tmp_csv), opts)
    assert total == 4 # 0xETH1, 0xCI1, 0xTOK1, 0xINT1
    
    rows = read_csv(tmp_csv)

    # Validate ETH transfer row
    eth_row = next(r for r in rows if r["Transaction Hash"] == "0xETH1")
    assert eth_row["Transaction Type"] == "ETH transfer"
    assert Decimal(eth_row["Value / Amount"]) == Decimal("1")
    assert eth_row["Asset Symbol / Name"] == "ETH"
    # gas fee = 21000 * 1 gwei = 21000e9 / 1e18 = 0.000021
    assert Decimal(eth_row["Gas Fee (ETH)"]) == Decimal("0.000021")

    # Contract Information row
    ci_row = next(r for r in rows if r["Transaction Hash"] == "0xCI1")
    assert ci_row["Transaction Type"] == "contract interaction"
    assert ci_row["Value / Amount"] == "0"
    # gas fee = 50,000 * 1 gwei = 50,000e9 / 1e18 = 0.00005 ETH
    assert Decimal(ci_row["Gas Fee (ETH)"]) == Decimal("0.00005")

    # Internal transfer row
    int_row = next(r for r in rows if r["Transaction Hash"] == "0xINT1")
    assert int_row["Transaction Type"] == "ETH transfer"
    assert Decimal(int_row["Value / Amount"]) == Decimal("0.5")

    # ERC-20 transfer row
    tok_row = next(r for r in rows if r["Transaction Hash"] == "0xTOK1")
    assert tok_row["Transaction Type"] == "ERC-20"
    assert tok_row["Asset Contract Address"] == "0xUSDC"
    # 1,000,000 / 10^6 = 1
    assert Decimal(tok_row["Value / Amount"]) == Decimal("1")