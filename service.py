import csv
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List

from client.interface import EthereumClient

CSV_FIELDS = [
    "Transaction Hash",
    "Date & Time",
    "From Address",
    "To Address",
    "Transaction Type",
    "Asset Contract Address",
    "Asset Symbol / Name",
    "Token ID",
    "Value / Amount",
    "Gas Fee (ETH)",
]

@dataclass
class ExportOptions:
    start_block: int = 0
    end_block: int | None = None  # None => latest
    chunk: int = 200_000


class EthereumService:
    """
    Processes per block-chunk, streaming rows to CSV immediately.
    """

    def __init__(self, client: EthereumClient) -> None:
        self.client = client

    def export_transactions(
        self, address: str, out_csv_path: str, opts: ExportOptions
    ) -> int:
        """
        Streams categorized transactions to CSV.
        Returns total rows written.
        """
        print(f"{address=} {out_csv_path=} {opts=}")
        
        end_block = (
            opts.end_block
            if opts.end_block is not None
            else self.client.get_latest_block()
        )

        total_rows = 0
        with open(out_csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
            writer.writeheader()

            # Process per block-chunk -> keeps memory bounded
            for chunk_start in range(opts.start_block, end_block + 1, opts.chunk):
                chunk_end = min(chunk_start + opts.chunk - 1, end_block)

                normal = self.client.fetch_normal_txs(
                    address, chunk_start, chunk_end, opts.chunk
                )
                internal = self.client.fetch_internal_txs(
                    address, chunk_start, chunk_end, opts.chunk
                )
                erc20 = self.client.fetch_erc20(
                    address, chunk_start, chunk_end, opts.chunk
                )
                erc721 = self.client.fetch_erc721(
                    address, chunk_start, chunk_end, opts.chunk
                )
                erc1155 = self.client.fetch_erc1155(
                    address, chunk_start, chunk_end, opts.chunk
                )

                token_hashes = {e.get("hash", "") for e in (erc20 + erc721 + erc1155)}
                internal_hashes = {e.get("hash", "") for e in internal}

                # Build gas map for this chunk
                gas_by_hash: Dict[str, Decimal] = {}
                for tx in normal:
                    gas_by_hash[tx.get("hash", "")] = compute_gas_fee_eth(tx)

                # Stream rows for this chunk
                rows_iter = self._rows_for_chunk(
                    normal,
                    internal,
                    erc20,
                    erc721,
                    erc1155,
                    token_hashes,
                    internal_hashes,
                    gas_by_hash,
                )

                # We sort within chunk by timestamp for nicer CSV; avoids global in-memory sort
                rows_sorted = sorted(
                    rows_iter, key=lambda r: (r["Date & Time"], r["Transaction Hash"])
                )
                for row in rows_sorted:
                    writer.writerow(row)
                    total_rows += 1

            return total_rows
        
    def _row_base(self, h: str, ts: str, frm: str, to: str) -> Dict:
        return {
            "Transaction Hash": h,
            "Date & Time": ts_to_iso(ts),
            "From Address": (frm or "").strip(),
            "To Address": (to or "").strip(),
            "Transaction Type": "",
            "Asset Contract Address": "",
            "Asset Symbol / Name": "",
            "Token ID": "",
            "Value / Amount": "",
            "Gas Fee (ETH)": "",
        }

    def _rows_for_chunk(
        self,
        normal: List[Dict],
        internal: List[Dict],
        erc20: List[Dict],
        erc721: List[Dict],
        erc1155: List[Dict],
        token_hashes: set[str],
        internal_hashes: set[str],
        gas_by_hash: Dict[str, Decimal],
    ) -> List[Dict]:
        out = []
        # 1) Normal: ETH transfers & contract interactions (if no token/internal)
        for tx in normal:
            h = tx.get("hash", "")
            ts = tx.get("timeStamp", "")
            frm, to = tx.get("from", ""), tx.get("to", "")
            val = int(tx.get("value", "0") or 0)
            if val > 0:
                row = self._row_base(h, ts, frm, to)
                row["Transaction Type"] = "ETH transfer"
                row["Asset Symbol / Name"] = "ETH"
                row["Value / Amount"] = str(wei_to_eth(val))
                row["Gas Fee (ETH)"] = str(gas_by_hash.get(h, Decimal(0)))
                out.append(row)
            else:
                if h not in token_hashes and h not in internal_hashes:
                    row = self._row_base(h, ts, frm, to)
                    row["Transaction Type"] = "contract interaction"
                    row["Value / Amount"] = "0"
                    row["Gas Fee (ETH)"] = str(gas_by_hash.get(h, Decimal(0)))
                    out.append(row)

        # 2) Internal ETH transfers
        for itx in internal:
            h = itx.get("hash", "")
            row = self._row_base(
                h, itx.get("timeStamp", ""), itx.get("from", ""), itx.get("to", "")
            )
            row["Transaction Type"] = "ETH transfer"
            row["Asset Symbol / Name"] = "ETH"
            row["Value / Amount"] = str(wei_to_eth(int(itx.get("value", "0") or 0)))
            row["Gas Fee (ETH)"] = str(gas_by_hash.get(h, Decimal(0)))
            out.append(row)

        # 3) ERC-20
        for e in erc20:
            h = e.get("hash", "")
            row = self._row_base(
                h, e.get("timeStamp", ""), e.get("from", ""), e.get("to", "")
            )
            row["Transaction Type"] = "ERC-20"
            row["Asset Contract Address"] = (e.get("contractAddress", "") or "").strip()
            row["Asset Symbol / Name"] = (
                e.get("tokenSymbol") or e.get("tokenName") or ""
            )
            row["Value / Amount"] = str(
                token_amount(e.get("value", "0"), e.get("tokenDecimal"))
            )
            row["Gas Fee (ETH)"] = str(gas_by_hash.get(h, Decimal(0)))
            out.append(row)

        # 4) ERC-721
        for e in erc721:
            h = e.get("hash", "")
            row = self._row_base(
                h, e.get("timeStamp", ""), e.get("from", ""), e.get("to", "")
            )
            row["Transaction Type"] = "ERC-721"
            row["Asset Contract Address"] = (e.get("contractAddress", "") or "").strip()
            row["Asset Symbol / Name"] = (
                e.get("tokenSymbol") or e.get("tokenName") or ""
            )
            row["Token ID"] = e.get("tokenID", "")
            row["Value / Amount"] = "1"
            row["Gas Fee (ETH)"] = str(gas_by_hash.get(h, Decimal(0)))
            out.append(row)

        # 5) ERC-1155
        for e in erc1155:
            h = e.get("hash", "")
            row = self._row_base(
                h, e.get("timeStamp", ""), e.get("from", ""), e.get("to", "")
            )
            row["Transaction Type"] = "ERC-1155"
            row["Asset Contract Address"] = (e.get("contractAddress", "") or "").strip()
            row["Asset Symbol / Name"] = (
                e.get("tokenSymbol") or e.get("tokenName") or ""
            )
            row["Token ID"] = e.get("tokenID", "")
            row["Value / Amount"] = e.get("tokenValue", "0")
            row["Gas Fee (ETH)"] = str(gas_by_hash.get(h, Decimal(0)))
            out.append(row)

        return out

def ts_to_iso(ts: str | int) -> str:
    try:
        ts_i = int(ts)
        return datetime.fromtimestamp(ts_i, tz=timezone.utc).isoformat()
    except Exception:
        return ""


def wei_to_eth(wei: int | str) -> Decimal:
    w = int(wei) if isinstance(wei, str) else wei
    return Decimal(w) / Decimal(10**18)


def token_amount(value: str, decimals: str | None) -> Decimal:
    dec = int(decimals) if decimals not in (None, "") else 0
    return Decimal(value) / (Decimal(10) ** dec if dec > 0 else Decimal(1))


def compute_gas_fee_eth(normal_tx: Dict) -> Decimal:
    gas_used = normal_tx.get("gasUsed")
    gas_price = normal_tx.get("gasPrice")
    if not gas_used or not gas_price:
        return Decimal(0)
    return wei_to_eth(int(gas_used) * int(gas_price))