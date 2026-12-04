# Bitcoin Rich List

A searchable ledger of 12,500 Bitcoin addresses with confirmed balances, spend history, and direct transaction links. Rankings are by address, not by person or consolidated wallet.

## Use the site

Open `docs/index.html` locally or visit the GitHub Pages site. It works without network access after download, except for optional explorer links. CSV and JSON exports carry exact satoshi values, confirmed receipt/spend counts, and the last received/spent transaction IDs and UTC block timestamps.

## Search and automated access

The [dataset index](https://applelamps.github.io/bitcoin-rich-list/data.html) explains the fields and links to HTML rank ranges that render without JavaScript. Use [llms.txt](https://applelamps.github.io/bitcoin-rich-list/llms.txt) to discover the [plain-text register](https://applelamps.github.io/bitcoin-rich-list/llms-full.txt), JSON and CSV. The [sitemap](https://applelamps.github.io/bitcoin-rich-list/sitemap.xml) lists canonical HTML pages.

## Update the snapshot

For a fresh observation window, supply a candidate file with at least 12,500 unique addresses and a buffer beyond the cutoff. The built-in sources alone stop short. Copy the previous snapshot before refreshing.

```sh
cp docs/snapshot.json /tmp/bitcoin-rich-list-previous.json
python3 refresh.py --warm-activity candidates.json --activity-cache /tmp/bitcoin-rich-list-activity --previous /tmp/bitcoin-rich-list-previous.json
python3 activity.py /tmp/bitcoin-rich-list-activity --previous /tmp/bitcoin-rich-list-previous.json
python3 build.py
```

- `refresh.py` unions candidates from ChainQuery, CoinLore, the first 1,000 SoChain ranks, the first 10,000 SatoshiBench UTXO snapshot ranks, and any additional candidates supplied with `--warm-activity`. It recomputes address balances from Esplora endpoints and records the observation window. It does not enumerate all Bitcoin UTXOs.
- The 12,500-address edition expands the prior snapshot at the same confirmed block. Candidate addresses beyond the original index coverage come from the public funded-address release linked in the snapshot. Their balances and activity are independently checked against confirmed history, excluding activity after the pinned block. The JSON records the block hash, per-row provenance, and verification dates. The candidate index is not a full UTXO census.
- `activity.py` checks the ranked addresses' confirmed output counts and scans newest-first confirmed histories until it has found the most recent receipt and spend. An address with no confirmed spent output is labeled “Never spent”. A receipt and a spend can come from the same transaction. Timestamps are from the associated blocks, in UTC.
- For an activity-only refresh, use `python3 activity.py /tmp/rich-list-activity-YYYY-MM-DD` with a new cache directory and run `build.py`. Reuse the same directory only to resume the same check. The ranking balance snapshot and activity check are separately timestamped.
- For a ranking refresh, you can pass `--previous /path/to/previous-snapshot.json` to `activity.py` to reuse prior, sufficiently confirmed receipt/spend records only when the corresponding cumulative output count is unchanged. Copy the previous snapshot before running `refresh.py`.
- For larger runs, pass `--warm-activity LOOKUP.json --activity-cache ACTIVITY_CACHE --previous OLD.json` to `refresh.py` to check activity alongside balances from the same address stats. LOOKUP.json must have an `addresses` array with at least the target count of unique entries; it only supplies candidate addresses, not published balances. Then run `activity.py ACTIVITY_CACHE --previous OLD.json` to validate and merge cached activity (or finish any missing addresses).
- `build.py` validates the ranking and activity fields, creates the CSV, and embeds the compact JSON into the standalone site, which generates the CSV locally when opened offline. It also regenerates search metadata, no-JavaScript rank pages, the sitemap and the AI guide from the same snapshot.

GitHub Pages serves **main /docs**. No build server, custom service credentials, or trackers are required. Published labels are source attributions, not proof of beneficial ownership.
