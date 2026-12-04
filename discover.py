"""Generate crawlable rank pages and agent-readable documentation from the snapshot."""
from decimal import Decimal, ROUND_HALF_UP
from html import escape
import json
from xml.etree.ElementTree import Element, SubElement, indent, tostring

BASE = 'https://applelamps.github.io/bitcoin-rich-list/'
REPO = 'https://github.com/AppleLamps/bitcoin-rich-list'
CHUNK = 100
EXPORTS = (
    ('snapshot.json', 'Full JSON snapshot', 'application/json', 'Every address and all snapshot, source and verification metadata.'),
    ('bitcoin-rich-list.csv', 'Full CSV export', 'text/csv', 'All rows and exact satoshi balances in a flat table.'),
    ('llms-full.txt', 'Full plain-text register', 'text/plain', 'All ranks with balances, latest confirmed activity and transaction IDs; no JavaScript required.'),
    ('bitcoin-rich-list.md', 'Full Markdown register', 'text/markdown', 'The complete register as one Markdown document: methodology, field definitions and all ranks in a Markdown table; no JavaScript required.'),
)
FIELDS = [
    ('rank', 'Position in the snapshot. Highest balance first; equal balances use the address string in ascending order.'),
    ('address', 'Public Bitcoin mainnet address, not an owner identifier. Match it exactly, including case.'),
    ('balance_sats', 'Confirmed funded satoshis minus confirmed spent satoshis. Divide by 100,000,000 for BTC.'),
    ('label', 'Optional source-attributed label, not proof of ownership. Null means no label was supplied.'),
    ('address_type', 'Address format as classified by the register.'),
    ('balance_source / balance_checked_utc', 'Explorer host used to check the confirmed balance and UTC time of that check.'),
    ('ever_spent', 'True if a confirmed transaction has spent an output paid to this address. False does not show that the funds are lost.'),
    ('confirmed_outputs_received / confirmed_outputs_spent', 'Counts of confirmed outputs paid to the address and of those outputs later spent. These count outputs, not transactions.'),
    ('last_received / last_spent', 'Latest confirmed transaction on the relevant side, with UTC block timestamp, height and transaction ID. A transaction can be on both sides. Last spent is null when no confirmed output was spent. CSV flattens these fields into separate columns.'),
    ('activity_source / activity_checked_utc', 'Explorer host used for the activity check and its UTC check time.'),
    ('activity_revalidated_from_utc / history_pages_checked', 'Optional prior activity check reused when confirmed output counts were unchanged and the event was sufficiently deep; number of confirmed history pages scanned during the check.'),
]
STYLE = """:root{color-scheme:light;--paper:#f3eee2;--page:#faf6eb;--ink:#231f19;--dark:#2b251d;--muted:#625a4d;--line:#c7bba7;--oxide:#872c20;--mono:"Courier New",monospace}
*{box-sizing:border-box}
body{margin:17px auto 40px;padding-inline:clamp(14px,3.5vw,56px);max-width:1480px;background:var(--paper);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
a{color:inherit;text-underline-offset:.19em}
a:hover{color:var(--oxide)}
:focus-visible{outline:2px solid var(--oxide);outline-offset:3px}
nav,footer{display:flex;justify-content:flex-start;flex-wrap:wrap;gap:5px 19px;font:700 .75rem var(--mono);padding:7px 0;text-transform:uppercase;letter-spacing:.04em}
nav{border-top:5px solid var(--oxide);border-bottom:1px solid var(--ink)}
main nav{border-top:1px solid var(--line)}
nav a,footer a{display:inline-flex;align-items:center;min-height:34px}
footer{margin-top:22px;border-top:1px solid var(--line);color:var(--muted)}
h1,h2{font-family:"Iowan Old Style",Palatino,Georgia,serif;line-height:1.08}
h1{font-size:clamp(2.2rem,6vw,4.4rem);letter-spacing:-.055em;margin:.37em 0 .2em}
h2{margin-top:1.25em}
p,dd{max-width:76ch}
dt{font-weight:750;color:var(--oxide);margin-top:10px}
dd{margin-inline-start:0}
.folio{display:grid;grid-template-columns:repeat(auto-fit,minmax(141px,1fr));gap:0 14px;list-style:none;padding:0}
.folio li{padding:7px 0;border-bottom:1px solid var(--line);font:.87rem var(--mono)}
.table-wrap{overflow:auto;border-block:1px solid var(--line)}
table{width:100%;border-collapse:collapse;text-align:left;font-size:.86rem;min-width:535px}
td,th{padding:8px;border-bottom:1px solid var(--line)}
thead th{background:var(--dark);color:var(--page);text-transform:uppercase;font:700 .73rem var(--mono)}
tbody tr:nth-child(odd){background:var(--page)}
tbody tr:focus-within,tbody tr:hover{background:#e7decc}
tbody th{background:transparent;color:var(--oxide)}
.address{font:700 .83rem var(--mono);overflow-wrap:anywhere;text-decoration-color:#a18d74}
.amount,.date{white-space:nowrap}.amount{text-align:right;font:700 .85rem var(--mono)}
@media(max-width:630px){
 body{margin-top:10px}
 .table-wrap{overflow:visible;border-top:3px solid var(--dark)}
 table{min-width:0;display:block}
 thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}
 tbody{display:block}
 tbody tr{display:grid;grid-template-columns:minmax(0,1fr) auto;padding:7px 6px;border-bottom:1px solid var(--line);gap:4px 8px}
 td,th{border:0;min-width:0;padding:0}
 tbody th{grid-column:1;grid-row:1}
 td:nth-child(2){grid-column:1/-1;grid-row:2}
 .amount{grid-column:2;grid-row:1}
 .date{font-size:.75rem}
 .date:last-child{text-align:right}
 .date::before{display:block;font:700 .62rem var(--mono);text-transform:uppercase;color:var(--muted)}
 .date:nth-child(4)::before{content:"Last received"}
 .date:nth-child(5)::before{content:"Last spent"}
}
"""

def btc(sats):
    return format((Decimal(sats) / Decimal(10**8)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP), ',.2f')

def exact_btc(sats):
    return format(Decimal(sats) / Decimal(10**8), ',.8f').rstrip('0').rstrip('.')

def seo(title, desc, url):
    return '\n'.join((
        f'<title>{escape(title)}</title>',
        f'<meta name="description" content="{escape(desc)}">',
        f'<link rel="canonical" href="{escape(url)}">',
        f'<link rel="describedby" href="{BASE}llms.txt">',
        f'<meta property="og:type" content="website">',
        f'<meta property="og:site_name" content="Bitcoin Rich List">',
        f'<meta property="og:title" content="{escape(title)}">',
        f'<meta property="og:description" content="{escape(desc)}">',
        f'<meta property="og:url" content="{escape(url)}">',
        '<meta name="twitter:card" content="summary">',
    ))

def snapshot_height(data):
    return data.get('balance_reconciliation', {}).get('balance_height', data['observed_tip_end'])

def dataset(data):
    count = len(data['addresses'])
    return {
        '@context': 'https://schema.org', '@type': 'Dataset', '@id': BASE + 'data.html#dataset',
        'name': f'Bitcoin Rich List: Top {count:,} Address Snapshot',
        'description': f'A dated ranking of {count:,} Bitcoin mainnet addresses by confirmed balance, with satoshi balances, latest confirmed receipts and spends, and transaction IDs.',
        'url': BASE + 'data.html', 'mainEntityOfPage': BASE + 'data.html',
        'identifier': f"bitcoin-mainnet-address-snapshot-{snapshot_height(data)}",
        'dateModified': data['snapshot_utc'], 'inLanguage': 'en', 'isAccessibleForFree': True,
        'keywords': ['Bitcoin', 'Bitcoin mainnet', 'Bitcoin rich list', 'address balance', 'satoshi'],
        'measurementTechnique': 'Rank confirmed UTXO balances in a candidate pool from independent rich lists; check confirmed address statistics and most recent confirmed transactions using Esplora endpoints.',
        'variableMeasured': ['Rank', 'Bitcoin mainnet address', 'Confirmed balance in satoshis', 'Confirmed output counts', 'Most recent confirmed receipt', 'Most recent confirmed spend'],
        'distribution': [{'@type': 'DataDownload', 'name': name, 'encodingFormat': mime,
                          'contentUrl': BASE + path} for path, name, mime, _ in EXPORTS],
    }

def structured(data):
    # Escape angle brackets inside the raw-text script element.
    return '<script type="application/ld+json">' + json.dumps(dataset(data)).replace('<', '\\u003c') + '</script>'

def render_page(title, desc, path, body, extra=''):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#f0ede3">
<link rel="icon" type="image/svg+xml" href="favicon.svg">
<link rel="stylesheet" href="data.css">
{seo(title, desc, BASE + path)}
{extra}
</head><body>
<nav aria-label="Site links"><a href="./">Bitcoin Rich List</a><a href="data.html">Dataset &amp; rank index</a><a href="llms.txt">AI guide</a></nav>
<main>{body}</main>
<footer><a href="{REPO}">Source on GitHub</a><a href="sitemap.xml">Sitemap</a></footer>
</body></html>
"""

def event_cell(event):
    if event is None:
        return 'Never spent'
    return f'<a href="https://mempool.space/tx/{event["txid"]}"><time datetime="{escape(event["utc"])}">{escape(event["utc"][:10])}</time></a>'

def generate(docs, data):
    rows = data['addresses']
    count = len(rows)
    checked = data['snapshot_utc']
    never = sum(not row['ever_spent'] for row in rows)
    def summary(format_btc):
        return (f'{count:,} ranked addresses at block {snapshot_height(data):,}. '
               f'Balance snapshot: {checked}. Activity checked through {data["activity_snapshot_utc"]}. '
               f'Total: {format_btc(data["total_sats"])} BTC. '
               f'No confirmed spends: {never:,} addresses. Cutoff: {format_btc(rows[-1]["balance_sats"])} BTC.')
    explanation = (
        'The ranking uses confirmed balances in a union of candidate addresses; it does not enumerate the entire UTXO set. '
        'Ranks are for addresses, not people or consolidated wallets. Dates are UTC block timestamps. '
        '“Last received” is the latest confirmed transaction paying the address. “Last spent” is the latest confirmed transaction spending an output paid to the address. '
        'Unconfirmed transactions are excluded. A null spend date in the JSON does not imply lost coins. '
        'USD display uses a separately timestamped BTC/USD Coinbase quote; satoshis are the primary values.'
    )
    chunks = [(f'ranks-{i+1}-{min(i+CHUNK,count)}.html', rows[i:i+CHUNK])
              for i in range(0, count, CHUNK)]
    label = lambda part: f'Ranks {part[0]["rank"]:,}–{part[-1]["rank"]:,}'
    exports_html = ''.join(f'<li><a href="{path}">{escape(name)}</a>: {escape(desc)}</li>'
                            for path, name, _, desc in EXPORTS)
    index = ''.join(f'<li><a href="{p}">{label(rs)}</a></li>' for p, rs in chunks)
    fields = ''.join(f'<dt>{escape(name)}</dt><dd>{escape(desc)}</dd>' for name, desc in FIELDS)
    counts = data['candidate_source_counts']
    source_links = ', '.join(f'<a href="{escape(data["sources"][source])}">{escape(source)}</a>'
                             for source in counts if source in data['sources'])
    body = f"""<h1>Bitcoin Rich List Dataset</h1>
<p>{escape(summary(btc))}</p>
<h2>Download the data</h2><ul>{exports_html}</ul>
<h2>Browse by rank, no JavaScript required</h2><ol class="folio">{index}</ol>
<h2 id="method">Sources and method</h2><p>{escape(explanation)}</p>
<p>{data['candidates_checked']:,} candidates checked. Candidate sources: {source_links}. The JSON includes provider URLs, exact timestamps, observed block heights and per-address provenance.</p>
<h2 id="fields">Field definitions</h2><dl>{fields}</dl>"""
    (docs/'data.html').write_text(render_page(
        f'Bitcoin Rich List Dataset: Top {count:,} Bitcoin Addresses',
        f'Download the top {count:,} Bitcoin addresses by confirmed BTC balance in JSON, CSV or plain text. Browse ranks or read the snapshot methodology.',
        'data.html', body, structured(data)), encoding='utf-8')
    (docs/'data.css').write_text(STYLE, encoding='utf-8')
    for n, (path, part) in enumerate(chunks):
        heading = label(part)
        neighbors = ['<a href="data.html">All rank ranges</a>']
        if n:
            prev, prev_part = chunks[n-1]
            neighbors.insert(0, f'<a rel="prev" href="{prev}">Previous: {label(prev_part)}</a>')
        if n+1 < len(chunks):
            nxt, nxt_part = chunks[n+1]
            neighbors.append(f'<a rel="next" href="{nxt}">Next: {label(nxt_part)}</a>')
        nav = '<nav aria-label="Rank ranges">' + ''.join(neighbors) + '</nav>'
        r_html = []
        for row in part:
            addr = escape(row['address'])
            rank = row['rank']
            attr = ' · '.join(x for x in (row['address_type'], row['label']) if x)
            r_html.append(f'<tr id="rank-{rank}"><th scope="row">{rank:,}</th>'
                          f'<td><a class="address" href="https://mempool.space/address/{addr}">{addr}</a><br>{escape(attr)}</td>'
                          f'<td class="amount" data-sats="{row["balance_sats"]}">{btc(row["balance_sats"])}</td>'
                          f'<td class="date">{event_cell(row["last_received"])}</td>'
                          f'<td class="date">{event_cell(row["last_spent"])}</td></tr>')
        body = f"""<h1>Bitcoin Rich List: {heading}</h1>
<p>Confirmed Bitcoin balances from the {escape(checked[:10])} snapshot at block {snapshot_height(data):,}. Activity dates are UTC.</p>
{nav}
<div class="table-wrap" role="region" aria-label="{heading} table" tabindex="0"><table>
<thead><tr><th scope="col">Rank</th><th scope="col">Address</th><th scope="col" class="amount">Balance (BTC)</th><th scope="col">Last received</th><th scope="col">Last spent</th></tr></thead>
<tbody>{''.join(r_html)}</tbody></table></div>
{nav}"""
        (docs/path).write_text(render_page(
            f'Bitcoin Rich List: {heading}',
            f'Bitcoin mainnet addresses at {heading.lower()} by confirmed BTC balance, with latest confirmed receipt and spend dates and direct transaction links.',
            path, body), encoding='utf-8')
    # Restrict cleanup to generated rank-page filenames when the dataset shrinks.
    import re
    expected = {path for path, _ in chunks}
    for path in docs.glob('ranks-*.html'):
        if path.name not in expected and re.fullmatch(r'ranks-\d+-\d+\.html', path.name):
            path.unlink()
    guide = [
        '# Bitcoin Rich List', '',
        '> A public, dated register of Bitcoin mainnet addresses ranked by confirmed BTC balance, with on-chain receipt and spend records.', '',
        summary(exact_btc), '', explanation, '',
        '## Data and documentation', '',
        f'- [Dataset, field definitions and methodology]({BASE}data.html): Start here to interpret the fields, dates, sources or scope.',
        *(f'- [{name}]({BASE}{path}): {desc}' for path, name, _, desc in EXPORTS),
        f'- [Interactive Bitcoin Rich List]({BASE}): Search, sort or filter the ranked addresses.', '',
        '## Rank ranges', '',
        *(f'- [{label(part)}]({BASE}{path}): Read only this slice of the register, with balances and linked activity.' for path, part in chunks), '',
        '## Optional', '',
        f'- [Source repository]({REPO}): Generator, provenance and update instructions.', '',
    ]
    (docs/'llms.txt').write_text('\n'.join(guide), encoding='utf-8')
    full = guide + [
        '## Complete rank table (tab-separated)', '',
        'All satoshi amounts are exact integers. A blank spend denotes no confirmed spent output. See the JSON for every provider and verification field.', '',
        'rank\taddress\tbalance_sats\tever_spent\tlast_received_utc\tlast_received_height\tlast_received_txid\tlast_spent_utc\tlast_spent_height\tlast_spent_txid\taddress_type\tlabel',
    ]
    for row in rows:
        def event_columns(e):
            return [str(e[key]) for key in ['utc', 'height', 'txid']] if e else ['', '', '']
        clean = lambda val: ' '.join(str(val or '').split())
        full.append('\t'.join([str(row['rank']), row['address'], str(row['balance_sats']),
                               str(row['ever_spent']).lower(), *event_columns(row['last_received']),
                               *event_columns(row['last_spent']), row['address_type'], clean(row['label'])]))
    (docs/'llms-full.txt').write_text('\n'.join(full) + '\n', encoding='utf-8')
    md = [
        '# Bitcoin Rich List: Top {:,} Bitcoin Addresses'.format(count), '',
        '> A public, dated register of Bitcoin mainnet addresses ranked by confirmed BTC balance, with on-chain receipt and spend records. '
        'This Markdown file is regenerated from the same snapshot as the website on every update, so agents and LLMs can read the complete register without JavaScript.', '',
        summary(exact_btc), '', '## Sources and method', '', explanation, '',
        f'{data["candidates_checked"]:,} candidates checked. See the [dataset page]({BASE}data.html) for provider URLs, exact timestamps and per-address provenance in the JSON snapshot.', '',
        '## Field definitions', '',
        *(f'- **{name}**: {desc}' for name, desc in FIELDS), '',
        '## Complete register', '',
        '| Rank | Address | Balance (BTC) | Balance (sats) | Ever spent | Last received (UTC) | Last received txid | Last spent (UTC) | Last spent txid | Type | Label |',
        '|---:|---|---:|---:|:---|:---|:---|:---|:---|:---|:---|',
    ]
    for row in rows:
        def md_event(e):
            return (e['utc'], e['txid']) if e else ('', '')
        r_utc, r_tx = md_event(row['last_received'])
        s_utc, s_tx = md_event(row['last_spent'])
        md.append('| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |'.format(
            row['rank'], row['address'], exact_btc(row['balance_sats']), row['balance_sats'],
            str(row['ever_spent']).lower(), r_utc, r_tx, s_utc, s_tx,
            row['address_type'] or '', (row['label'] or '').replace('|', '/')))
    (docs/'bitcoin-rich-list.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    sitemap = Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    # Omit lastmod rather than claim the snapshot timestamp records all page edits.
    for path in ['', 'data.html', *(path for path, _ in chunks)]:
        SubElement(SubElement(sitemap, 'url'), 'loc').text = BASE + path
    indent(sitemap)
    (docs/'sitemap.xml').write_bytes(tostring(sitemap, encoding='utf-8', xml_declaration=True) + b'\n')
