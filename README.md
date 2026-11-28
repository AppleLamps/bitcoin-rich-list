# Bitcoin Rich List

A responsive, static top-100 Bitcoin address ranking. It shows confirmed balances, a timestamped USD estimate, address provenance, direct explorer links, and CSV/JSON exports. It is an address ranking, not a ranking of people or grouped wallets.

## Run or publish

Open `docs/index.html` directly, or serve the `docs` directory with `python3 -m http.server --directory docs`. On GitHub Pages select **Deploy from a branch** and choose **main /docs**.

## Refresh the snapshot

```sh
python3 refresh.py
python3 build.py
```

The refresh unions ChainQuery, CoinLore, and SoChain candidates, queries each public address using Mempool.space (Blockstream and BTCScan as fallbacks), recomputes exact confirmed satoshi balances, ranks the result and records the observed tip range. It intentionally does not replace the checked-in snapshot if queries fail. These address indexes seed coverage; the project does not enumerate every Bitcoin UTXO. A changing tip means the figures are not an atomic single-block view. Optional labels are ChainQuery attributions, not statements about beneficial ownership. Price is the concurrent Mempool.space USD quote.

All generated files are committed under `docs/`; no build service, credentials, or tracking scripts are needed.
