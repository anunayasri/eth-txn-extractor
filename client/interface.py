from abc import ABC, abstractmethod
from typing import List, Dict


class EthereumClient(ABC):
    @abstractmethod
    def get_latest_block(self) -> int:
        raise NotImplementedError
    
    @abstractmethod
    def fetch_normal_txs(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        raise NotImplementedError

    @abstractmethod
    def fetch_internal_txs(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        raise NotImplementedError

    @abstractmethod
    def fetch_erc20(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        raise NotImplementedError

    @abstractmethod
    def fetch_erc721(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        raise NotImplementedError

    @abstractmethod
    def fetch_erc1155(
        self, address: str, startblock: int, endblock: int, chunk: int
    ) -> List[Dict]:
        raise NotImplementedError
