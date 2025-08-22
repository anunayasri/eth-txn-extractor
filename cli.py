import argparse
import os
import sys

from client.etherscan_client import EtherscanClient
from service import EthereumService, ExportOptions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--address", required=True, help="Ethereum wallet address")
    parser.add_argument("--out", required=True, help="Output CSV path")
    parser.add_argument(
        "--start-block", type=int, default=0, help="Start block (default: 0)"
    )
    parser.add_argument(
        "--end-block", type=int, default=-1, help="End block (default: latest)"
    )
    parser.add_argument("--chunk", type=int, default=200_000)

    args = parser.parse_args()

    api_key = os.getenv("ETHERSCAN_API_KEY")
    if not api_key:
        print("ERROR: Provide env var ETHERSCAN_API_KEY", file=sys.stderr)
        sys.exit(1)

    client = EtherscanClient(api_key=api_key)
    start_block: int = max(0, args.start_block)
    end_block: int | None = args.end_block if args.end_block >= 0 else None

    service = EthereumService(client)

    end_block = None if args.end_block < 0 else args.end_block
    opts = ExportOptions(
        start_block=max(0, args.start_block),
        end_block=end_block,
        chunk=args.chunk,
    )

    total = service.export_transactions(args.address, args.out, opts)
    print(f"Done. Wrote {total} rows to {args.out}")

main()
