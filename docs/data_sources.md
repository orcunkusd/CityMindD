# Environmental sources and limitations

| Source | Supported local processing | Guard |
|---|---|---|
| OpenAQ İzmir | PM2.5 station 2946, sensor 2078778, offset-aware measurements persisted by explicit import | Only the fixed local envelope and validated rows. No automatic discovery, polling or station expansion |
| İzmir Municipality | PM10 and SO2 region records, daily local dates | Region is distinct from a station. Same-day records cannot establish an exact observation instant |
| Vienna Lumes | Station candidates, PM2.5, PM10, NO2, NOx, O3, SO2 and CO with source periods | Windows and timestamp semantics stay separate. No promotion to verified history |
| Barcelona XVPCA | Station candidates, PM2.5, PM10, NO2, NO, NOx, O3, SO2 and CO across hour fields | Preserve missing hours, truncation indicators and unresolved temporal meaning |
| Modeled weather | Auxiliary evidence from the local cache | Cannot confirm an independent pollutant measurement |

The OpenAQ discovery adapter limits a station search to 100 results within 25 km of İzmir. Discovery is a separate network operation and is disabled in this release path. The local station identity is fixed. Municipal parsers identify station or region candidates from approved synthetic input. Use the Multi-City catalog for source identifiers, timezone, attribution and outstanding requirements. Optional activation, expiry and quotas cover built-in fixtures only.

Normalize supported mass concentrations to µg/m³. Convert mg/m³ by multiplying by 1,000 where source units allow. Never infer a gas conversion from volume units, pool averaging periods or substitute a neighboring city. Preserve source date semantics and UTC offsets. Keep invalid, quarantined, missing and conflicting counts distinct. The operational history merges a bounded raw cache with saved UTC readings. Duplicate timestamps with the same concentration are idempotent. Conflicting values abort the transaction. A local file cannot prove remote origin or licensing. See [operator limits](local-product.md).

Remote adapters use the existing bounded network client, provider allowlists and timeout policy. Honor retry limits, rate responses and Retry-After within the allowed delay. Some profiles prohibit retries. The private launcher makes no remote poll and schedules no automatic retry. A local operator command that times out must be reconciled against history before resubmission.

The 24-hour freshness test and prototype thresholds above 15 and 35 µg/m³ are engineering heuristics. AQI remains unavailable without an approved standard, matching units and averaging periods, sufficient verified coverage, rounding rules and breakpoints. The demo supplies 720 hourly instants per station, two stations per city and six synthetic pollutants. It is independent of parser coverage. Synthetic means and comparisons have no regulatory significance.
