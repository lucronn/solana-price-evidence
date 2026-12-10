"""Render a self-contained HTML price evidence report."""

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html import escape
from urllib.parse import urlsplit


PROVIDERS = {
    "CoinGecko API": ("Powered by", "CoinGecko API", "https://www.coingecko.com/en/api/",
                     {"api.coingecko.com", "pro-api.coingecko.com"}),
    "GeckoTerminal": ("Data provided by", "GeckoTerminal", "https://www.geckoterminal.com/",
                     {"api.geckoterminal.com"}),
}

STATUS_LABELS = {
    "included": "Selected",
    "other_pool": "Another pool selected",
    "missing_price": "Price unavailable",
    "missing_reserve": "Reserve unavailable",
    "missing_activity": "Activity unavailable",
    "below_reserve": "Below reserve minimum",
    "below_activity": "Below activity minimum",
    "missing_venue": "Venue unavailable",
}

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _safe_text(value):
    return escape(str(value), quote=True)


def _display(value, prefix="", suffix=""):
    if value is None:
        return '<span class="missing">Unavailable</span>'
    return f"{prefix}{_safe_text(value)}{suffix}"


def _format_price(value):
    if value is None:
        return _display(None)
    price = Decimal(value)
    magnitude = price.adjusted()
    if magnitude < -12 or magnitude > 14:
        return _display(f"{price:.5E}", "$")
    places = max(6, 5 - magnitude) if price else 6
    digits = f"{price:,.{places}f}".rstrip("0").rstrip(".")
    integer, _, fractional = digits.partition(".")
    return _display(f"{integer}.{fractional.ljust(2, '0')}", "$")


def _format_reserve(value):
    if value is None:
        return _display(None)
    return _display(format(Decimal(value), ",.2f"), "$")


def _bps(value, *, signed=False):
    if value is None:
        return _display(None)
    deviation = Decimal(value)
    if deviation and deviation.copy_abs() < Decimal("0.01"):
        return _display(f"{deviation:+.2E}" if signed else f"{deviation:.2E}", suffix=" bps")
    prefix = "+" if signed and deviation > 0 else ""
    return _display(format(deviation, ",.2f"), prefix, " bps")


def _safe_source_url(source_url, hosts):
    if not isinstance(source_url, str):
        return ""
    try:
        parts = urlsplit(source_url)
    except ValueError:
        return ""
    if parts.scheme != "https" or parts.netloc not in hosts or not parts.path.isascii():
        return ""
    return f"https://{parts.netloc}{parts.path}"


def _valid_address(address):
    if not isinstance(address, str) or not 32 <= len(address) <= 44:
        return False
    value = 0
    for character in address:
        digit = BASE58.find(character)
        if digit < 0:
            return False
        value = value * 58 + digit
    leading_zero_bytes = len(address) - len(address.lstrip("1"))
    return leading_zero_bytes + (value.bit_length() + 7) // 8 == 32


def _time_label(value):
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if timestamp.tzinfo is not None:
            timestamp = timestamp.astimezone(timezone.utc)
            return timestamp.strftime("%d %b %Y, %H:%M:%S UTC")
    except (AttributeError, ValueError, OverflowError):
        pass
    return value


def _time(value):
    return f'<time datetime="{_safe_text(value)}">{_safe_text(_time_label(value))}</time>'


def _benchmark_section(benchmark, source):
    if not benchmark:
        return ""
    freshness = _time(benchmark["updated_at"])
    difference = benchmark["difference_bps"]
    if benchmark["stale"]:
        freshness += ' <span class="stale">Stale</span>'
        comparison = _display(None)
    elif difference is None:
        comparison = '<span class="missing">Solana reference unavailable</span>'
    else:
        comparison = _bps(difference, signed=True)
    label, name, home, _ = PROVIDERS["CoinGecko API"]
    credit = ""
    if source != name:
        credit = f'<p>{label} <a href="{home}">{name}</a></p>'

    return f"""<section class="benchmark" aria-labelledby="benchmark-title">
  <h2 id="benchmark-title">Global market benchmark</h2>
  <dl class="benchmark-values">
    <div><dt>CoinGecko price</dt><dd>{_format_price(benchmark["price_usd"])}</dd></div>
    <div><dt>Solana reference vs. benchmark</dt><dd>{comparison}</dd></div>
    <div><dt>Price updated</dt><dd>{freshness}</dd></div>
  </dl>
  <p>CoinGecko may include some of the same pools in its market price. Execution prices depend on order size and market conditions.</p>
  {credit}
</section>"""


def _deviation_chart(pools):
    entries = []
    for pool in pools:
        if pool["status"] != "included" or pool["deviation_bps"] is None:
            continue
        try:
            deviation = Decimal(pool["deviation_bps"])
        except (InvalidOperation, TypeError, ValueError):
            continue
        if deviation.is_finite():
            entries.append((deviation, pool["venue"], pool["deviation_bps"]))

    if not entries:
        return ""

    extent = max(deviation.copy_abs() for deviation, _, _ in entries)
    extent = extent or Decimal(1)
    scale = _bps(extent).removesuffix(" bps")
    bars = []
    for deviation, venue, label in sorted(entries, key=lambda entry: entry[0]):
        label = _bps(label, signed=True)
        if deviation:
            width = round(deviation.copy_abs() / extent * 500) / 10
            direction = "lower" if deviation < 0 else "higher"
            mark = f'<span class="bar {direction}" style="--width:{width}%"></span>'
        else:
            mark = '<span class="zero"></span>'
        bars.append(
            f'<li><span class="chart-venue">{_display(venue)}</span>'
            f'<span class="track" aria-hidden="true">{mark}</span>'
            f'<span class="chart-value">{label}</span></li>'
        )

    return f"""<section class="chart" aria-labelledby="chart-title">
  <h2 id="chart-title">Price deviation by venue</h2>
  <p>Selected pool prices relative to the reference, in basis points. The center line is the reference price.</p>
  <div class="axis" aria-hidden="true"><div><span>−{scale}</span><span>0</span><span>+{scale}</span></div></div>
  <ul class="bars">{"".join(bars)}</ul>
</section>"""


def _pool_row(pool):
    address = pool["pool_address"]
    pool_name = _safe_text(pool["pool_name"])
    if _valid_address(address):
        url = f"https://www.geckoterminal.com/solana/pools/{address}"
        pool_name = f'<a href="{url}">{pool_name}</a>'
    status = _safe_text(STATUS_LABELS.get(pool["status"], pool["status"]))
    status_class = "selected" if pool["status"] == "included" else "reason"
    return f"""<tr>
  <th scope="row">{pool_name}<code>{_safe_text(address)}</code></th>
  <td>{_display(pool["venue"])}</td>
  <td class="number">{_format_price(pool["price_usd"])}</td>
  <td class="number">{_format_reserve(pool["reserve_usd"])}</td>
  <td class="number">{_display(pool["swaps_1h"])}</td>
  <td class="number">{_bps(pool["deviation_bps"], signed=True)}</td>
  <td><span class="{status_class}">{status}</span></td>
</tr>"""


STYLES = """
:root {
  color-scheme: light;
  --canvas: #f5f3fb;
  --paper: #ffffff;
  --ink: #22203a;
  --muted: #57566d;
  --line: #dcd7e9;
  --lower: #76509f;
  --higher: #08766f;
  --display: "Instrument Serif", Georgia, serif;
  --body: Inter, system-ui, sans-serif;
  --mono: "IBM Plex Mono", ui-monospace, Menlo, monospace;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--canvas);
  color: var(--ink);
  font: 1rem/1.6 var(--body);
}
main, footer {
  width: min(100% - clamp(1.25rem, 8vw, 7rem), 76rem);
  margin-inline: auto;
}
a { color: #57358a; text-decoration-thickness: .08em; text-underline-offset: .19em; }
a:hover { text-decoration-thickness: .14em; }
:focus-visible { outline: 3px solid #57358a; outline-offset: 4px; }
.skip { position: absolute; inset: .75rem auto auto .75rem; transform: translateY(-160%); }
.skip:focus { transform: none; background: var(--paper); padding: .5rem; }
h1, h2, p, dl, dd { margin: 0; }
h1, h2 { font-family: var(--display); font-weight: 400; }
h1 { font-size: clamp(2.25rem, 6vw, 5.3rem); letter-spacing: -.055em; line-height: 1.03; }
h2 { font-size: clamp(1.45rem, 3vw, 2.1rem); line-height: 1.15; letter-spacing: -.025em; }
.header {
  display: grid;
  grid-template-columns: 1.4fr minmax(0, 1fr);
  align-items: end;
  gap: clamp(1.35rem, 5vw, 4.5rem);
  border-top: .3rem solid var(--lower);
  padding: clamp(1.8rem, 7vw, 5.5rem) 0 clamp(1.4rem, 4vw, 3rem);
}
.header dt { color: var(--muted); font-size: .84rem; font-weight: 650; }
.header dd + dt { margin-top: .4rem; }
.header h1, .asset-name { overflow-wrap: anywhere; }
.asset-name { color: var(--muted); margin-block-start: .45rem; }
code { font: .78rem/1.5 var(--mono); overflow-wrap: anywhere; }
.quote {
  display: grid;
  grid-template-columns: 1.25fr 1fr;
  gap: clamp(1rem, 4vw, 3rem);
  align-items: center;
  padding: clamp(1.2rem, 4vw, 3rem);
  background: #eae3f6;
  border-radius: .45rem .45rem 0 0;
}
.metric dt, .stats dt { color: #4c4562; font-size: .88rem; font-weight: 650; }
.price { font: 400 clamp(1.9rem, 5vw, 4.3rem)/1.1 var(--display); overflow-wrap: anywhere; }
.price-absent { font: 400 clamp(1.6rem, 4vw, 2.5rem)/1.15 var(--display); }
.quote p { margin-top: .6rem; max-width: 56ch; }
.stats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
.stats div { border-inline-start: 1px solid #c7b9de; padding-inline-start: .75rem; }
.stats dd { font-size: 1.15rem; font-weight: 630; overflow-wrap: anywhere; }
.number, .chart-value, .stats dd, .price, .benchmark-values dd { font-variant-numeric: tabular-nums; }
.benchmark, .chart, .criteria { background: var(--paper); border: 1px solid var(--line); border-top: 0; }
.benchmark { padding: clamp(1.2rem, 4vw, 2.35rem) clamp(1.2rem, 4vw, 3rem); }
.benchmark h2 { font-size: clamp(1.32rem, 2.3vw, 1.8rem); }
.benchmark-values { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .8rem 1.2rem; margin-top: .8rem; }
.benchmark-values div { border-inline-start: 2px solid #b9abd2; padding-inline-start: .75rem; }
.benchmark-values dt { color: var(--muted); font-size: .84rem; }
.benchmark-values dd { font-weight: 650; overflow-wrap: anywhere; }
.benchmark p { margin-top: .65rem; color: var(--muted); font-size: .9rem; max-width: 72ch; }
.stale { color: #7b3d07; margin-inline-start: .35rem; }
.chart { padding: clamp(1.2rem, 4vw, 3rem); }
.chart p, .criteria p { color: var(--muted); margin-top: .5rem; max-width: 72ch; }
.bars { margin: 0; padding: 0; list-style: none; }
.bars li, .axis { display: grid; grid-template-columns: minmax(6ch, 1fr) minmax(0, 4fr) minmax(8ch, 1fr); }
.bars li { border-block-end: 1px solid var(--line); align-items: center; min-height: 2.55rem; }
.axis {
  margin: 1.25rem 0 0;
  color: var(--muted);
  font-size: .75rem;
}
.axis div { grid-column: 2; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .2rem; }
.axis span { overflow-wrap: anywhere; }
.axis span:nth-child(2) { text-align: center; }
.axis span:last-child { text-align: right; }
.chart-venue, .chart-value { font-size: .85rem; overflow-wrap: anywhere; }
.chart-venue { padding-right: .35rem; }
.chart-value { padding-left: .35rem; text-align: right; }
.track {
  display: block;
  position: relative;
  align-self: stretch;
  background: linear-gradient(to right, transparent 50%, #8c849e 50%, #8c849e calc(50% + 1px), transparent calc(50% + 1px));
}
.bar, .zero { position: absolute; inset-block-start: calc(50% - .26rem); height: .52rem; }
.bar { width: var(--width); }
.lower { right: 50%; background: var(--lower); border-radius: .2rem 0 0 .2rem; }
.higher { left: 50%; background: var(--higher); border-radius: 0 .2rem .2rem 0; }
.zero { left: calc(50% - .25rem); width: .5rem; background: var(--ink); border-radius: 100%; }
.criteria { padding: clamp(1.15rem, 4vw, 2rem) clamp(1.2rem, 4vw, 3rem); border-radius: 0 0 .45rem .45rem; }
.criteria h2 { font-size: 1.28rem; }
.criteria ul { margin: .65rem 0 0; padding: 0; display: flex; flex-wrap: wrap; gap: .4rem 1.3rem; list-style: none; font-size: .88rem; }
.evidence { margin: clamp(2.3rem, 6vw, 4.25rem) 0 2rem; }
.scroll-note { color: var(--muted); font-size: .86rem; margin: .5rem 0; }
.table-scroll { overflow: auto; margin-top: .85rem; border: 1px solid var(--line); border-radius: .45rem; background: var(--paper); }
table { width: 100%; min-width: 47rem; border-collapse: collapse; font-size: .875rem; }
thead { background: #ede9f6; }
th, td { padding: .75rem clamp(.55rem, 1.5vw, 1.25rem); text-align: left; vertical-align: top; overflow-wrap: anywhere; }
tbody tr + tr { border-block-start: 1px solid var(--line); }
tbody th { font-weight: 620; min-width: 10rem; }
tbody code { color: var(--muted); display: block; margin-top: .2rem; font-size: .72rem; }
th.number, td.number { text-align: right; }
td.number { white-space: nowrap; }
.selected { color: #005f58; font-weight: 650; }
.reason, .missing { color: var(--muted); }
.empty-table { padding: 1.25rem; }
footer {
  display: flex;
  gap: .5rem 1.5rem;
  flex-wrap: wrap;
  padding: .95rem 0 2.25rem;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: .86rem;
}
footer details { flex-basis: 100%; }
footer summary { cursor: pointer; width: fit-content; }
footer code { display: block; margin-block-start: .3rem; }
@media (max-width: 44rem) {
  .header, .quote { grid-template-columns: minmax(0, 1fr); }
  .benchmark-values { grid-template-columns: minmax(0, 1fr); }
  .chart-value { font-size: .78rem; }
}
@media (min-width: 55rem) {
  .scroll-note { display: none; }
}
@media print {
  body { background: white; }
  main, footer { width: 100%; }
  .header { padding-top: 1rem; }
  .skip, .scroll-note { display: none; }
  .table-scroll { overflow: visible; }
  table { min-width: 0; }
  tr { break-inside: avoid; }
}
"""


def render_report(report: dict) -> str:
    """Format a report from the collector without external scripts or styles."""
    summary = report["summary"]
    parameters = report["parameters"]
    pools = report["pools"]
    mint = _safe_text(report["token"])
    asset_symbol = report.get("asset_symbol")
    asset_name = report.get("asset_name")
    heading = "Solana price<br>evidence"
    subtitle = ""
    if asset_symbol or asset_name:
        heading = f"Price evidence<br>for {_safe_text(asset_symbol or asset_name)}"
        if asset_symbol and asset_name and asset_name != asset_symbol:
            subtitle = f'<p class="asset-name">{_safe_text(asset_name)}</p>'
    time = _time(report["fetched_at"])
    source_label, source, source_home, hosts = PROVIDERS.get(
        report["source"], ("Data provided by", report["source"], "", set())
    )
    attribution = _safe_text(source)
    if source_home:
        attribution = f'<a href="{source_home}">{attribution}</a>'
    source_url = _safe_source_url(report["source_url"], hosts)
    source_link = ""
    if source_url:
        source_link = f'<a href="{_safe_text(source_url)}">Provider endpoint</a>'
    response_digest = ""
    if report.get("response_sha256"):
        response_digest = (
            '<details><summary>Captured response SHA-256</summary>'
            f'<code>{_safe_text(report["response_sha256"])}</code></details>'
        )

    if summary["reference_usd"] is None:
        reference = (
            '<p class="price-absent">Insufficient venues for a reference price</p>'
            f'<p>Found {_display(summary["venues"])} distinct qualifying venues. '
            f'The report requires {_display(parameters["min_venues"])}.</p>'
        )
        chart = ""
    else:
        reference = (
            '<dl class="metric"><dt>Solana reference price</dt>'
            f'<dd class="price">{_format_price(summary["reference_usd"])}</dd></dl>'
            '<p>Median of the selected pools’ USD prices.</p>'
        )
        chart = _deviation_chart(pools)

    evidence = "".join(_pool_row(pool) for pool in pools)
    if pools:
        table = f"""<p class="scroll-note">Scroll across the table to see every column.</p>
<div class="table-scroll" role="region" aria-label="Pool evidence table" tabindex="0">
  <table aria-labelledby="evidence-title">
    <thead><tr>
      <th scope="col">Pool</th><th scope="col">Venue</th>
      <th scope="col" class="number">Price (USD)</th>
      <th scope="col" class="number">Reserve (USD)</th>
      <th scope="col" class="number">Swaps (1h)</th>
      <th scope="col" class="number">Deviation</th><th scope="col">Selection</th>
    </tr></thead>
    <tbody>{evidence}</tbody>
  </table>
</div>"""
    else:
        table = '<p class="empty-table">The provider returned no pools for this mint.</p>'

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Solana price evidence</title>
  <style>{STYLES}</style>
</head>
<body>
<a class="skip" href="#evidence-title">Skip to pool evidence</a>
<main>
  <header class="header">
    <div><h1>{heading}</h1>{subtitle}</div>
    <dl>
      <dt>Solana token mint</dt><dd><code>{mint}</code></dd>
      <dt>Collected</dt><dd>{time}</dd>
      <dt>Source</dt><dd>{source_label} {attribution}</dd>
    </dl>
  </header>
  <section class="quote" aria-label="Price summary">
    <div>{reference}</div>
    <dl class="stats">
      <div><dt>Pools returned</dt><dd>{_display(summary["pools_returned"])}</dd></div>
      <div><dt>Qualifying pools</dt><dd>{_display(summary["pools_eligible"])}</dd></div>
      <div><dt>Qualifying venues</dt><dd>{_display(summary["venues"])}</dd></div>
      <div><dt>Price range</dt><dd>{_bps(summary["range_bps"])}</dd></div>
    </dl>
  </section>
  {_benchmark_section(report.get("benchmark"), source)}
{chart}
  <section class="criteria" aria-labelledby="criteria-title">
    <h2 id="criteria-title">Selection criteria</h2>
    <p>The report selects the qualifying pool with the highest reported USD reserve at each venue.</p>
    <p>The sample uses the provider’s first page of up to 20 pools. Venue labels are DEX identifiers and can share an operator.</p>
    <p>Displayed amounts are rounded. The JSON report retains the full precision.</p>
    <ul>
      <li>Reserve ≥ {_display(parameters["min_reserve_usd"], "$")}</li>
      <li>Swaps in one hour ≥ {_display(parameters["min_swaps_1h"])}</li>
      <li>Distinct venues required ≥ {_display(parameters["min_venues"])}</li>
    </ul>
  </section>
  <section class="evidence" aria-labelledby="evidence-title">
    <h2 id="evidence-title" tabindex="-1">Pool evidence</h2>
    {table}
  </section>
</main>
<footer>{source_link}{response_digest}</footer>
</body>
</html>
"""
