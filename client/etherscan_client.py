import time
from typing import Iterable, Dict, List

import requests

ETHERSCAN_BASE = "https://api.etherscan.io/api"
DEFAULT_PAGE_SIZE = 1000  # results per page for Etherscan
MAX_RETRIES=3

class RateLimiter:
    def __init__(self, qps) -> None:
        self.min_interval = 1.0 / max(qps, 0.001)
        self._last = 0.0

    def wait(self) -> None:
        now = time.time()
        delta = now - self._last
        if delta < self.min_interval:
            time.sleep(self.min_interval - delta)
        self._last = time.time()


class RateLimitExceeded(Exception):
    def __init__(self, message):
        self.message = message
        super().__init__(self.message)


class EtherscanClient:
    def __init__(self, api_key: str, base_url: str = ETHERSCAN_BASE):
        self.api_key = api_key
        self.base_url = base_url
        self.session = requests.Session()
        self.rate = RateLimiter(qps=2)  # 2 requests per sec

    def get_latest_block(self) -> int:
        data = self.get({"module": "proxy", "action": "eth_blockNumber"})
        result = data.get("result")
        if not result:
            raise RuntimeError("Unable to fetch latest block")
        return int(result, 16)

    def get(self, params: dict) -> dict:
        params = dict(params)
        params["apikey"] = self.api_key

        retries = 0
        while True:
            try:
                r = self.session.get(self.base_url, params=params, timeout=30)

                r.raise_for_status()

                data = r.json()
                """
                Etherscan api error:
                Http Status Code: 200
                {
                    "status":"0",
                    "message":"NOTOK",
                    "result":"Max rate limit reached, please use API Key for higher rate limit"
                }
                """
                if (
                    isinstance(data, dict)
                    and data.get("status") == "0"
                    and data.get("message") == "NOTOK"
                ):
                    msg = str(data.get("result"))
                    if "rate limit" in msg.lower():
                        raise RateLimitExceeded(message=msg)

                    elif "Missing/Invalid API Key" in msg:
                        raise RuntimeError("Missing/Invalid API Key")

                    # Raise error for unrecognised responses
                    raise RuntimeError(f"Unrecognised Etherscan api response: {r.content}")
                
                return data
            
            except RateLimitExceeded:
                retries += 1
                if retries > MAX_RETRIES:
                    raise
                self.rate.wait()
            

    def paged_call(
        self,
        module: str,
        action: str,
        address: str,
        startblock: int,
        endblock: int,
        sort: str = "desc",
    ) -> Iterable[dict]:
        page = 1
        while True:
            params = {
                "module": module,
                "action": action,
                "address": address,
                "startblock": startblock,
                "endblock": endblock,
                "page": page,
                "offset": DEFAULT_PAGE_SIZE,
                "sort": sort,
            }
            data = self.get(params)
            result = data.get("result", [])
            if not isinstance(result, list):
                # Etherscan sometimes returns string "No transactions found"
                break
            if not result:
                break
            for item in result:
                yield item
            if len(result) < DEFAULT_PAGE_SIZE:
                break
            page += 1

            # To avoid rate limit using a naive solution to sleep.
            # TODO: Use exponential backoff for rate limit errors
            self.rate.wait()
    
    def iterate_by_block_chunks(
        self,
        address: str,
        action: str,
        startblock: int,
        endblock: int,
        chunk: int,
    ) -> Iterable[Dict]:
        module = "account"
        for chunk_start in range(startblock, endblock + 1, chunk):
            chunk_end = min(chunk_start + chunk - 1, endblock)
            yield from self.paged_call(module, action, address, chunk_start, chunk_end)

    def fetch_normal_txs(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        return list(
            self.iterate_by_block_chunks(address, "txlist", startblock, endblock, chunk)
        )

    def fetch_internal_txs(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        return list(
            self.iterate_by_block_chunks(
                address, "txlistinternal", startblock, endblock, chunk
            )
        )

    def fetch_erc20(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        return list(
            self.iterate_by_block_chunks(
                address, "tokentx", startblock, endblock, chunk
            )
        )

    def fetch_erc721(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        return list(
            self.iterate_by_block_chunks(
                address, "tokennfttx", startblock, endblock, chunk
            )
        )

    def fetch_erc1155(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        return list(
            self.iterate_by_block_chunks(
                address, "token1155tx", startblock, endblock, chunk
            )
        )
