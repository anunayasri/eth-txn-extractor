# Extract Wallet Transactions

## Setup

Setup virtual env

```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

This is a command line client to initiate the transactions query from Etherscan. Script accepts the following params -

```
--address : wallet address
--start-block : the integer block number to start searching for transactions
--end-block : [optional] the integer block number to stop searching for transactions
--chunk : [optional] the integer representing the block chunk size
--out : csv file path
```

Run the script

```
export ADDR="<wallet address>"
python cli.py --address $ADDR --start-block 0 --chunk 20_000_000 --out sample.csv
```

Running Tests

```
PYTHONPATH=$PWD pytest
```

## Architecture

The program is divided into 3 layers:

1. cli : Contains cli code to accept params and trigger the service layer.
2. service : The core logic to trigger Ethereum api and generate csv. Etherscan api is used. But the code is generic to use other apis too.
3. client : Etherscan client to query the api. We can implement other apis using the interface(abstract class) `EthereumClient`.

Client layer

* We query the blocks in chuncks. Current code query sequentially, however we can easily implement a threaded(or async)
    version where each thread queries a block chunk in parallel.
* Each block chunk, can have thousands of transactions. We pagination for efficient querying.
* A naive rate limiting approach is implemented to prevent rate limiting error.

Improvements:

* For simplicity, fault tolerance is not implemented in the program. It will be needed for large wallets.
* Concurrent/async query of the api, if your account supports higher rate limit quotas.
