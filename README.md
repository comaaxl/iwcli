# intelli-warehouse-cli

`iwcli` provides scriptable access to the Warehouse `/api/v1` API without a direct
PostgreSQL connection.

## Profiles

- `dev`: `http://127.0.0.1:8000`
- `test`: `http://10.211.55.5:8000`
- `prod`: requires `WAREHOUSE_BASE_URL`

## Basic usage

```bash
iwcli auth login --profile test
iwcli tables --profile test
iwcli columns dwa.orders --profile test
iwcli query run --sql "SELECT 1" --profile test
iwcli query stream --sql "SELECT * FROM dwa.orders" --profile test
iwcli download --sql "SELECT * FROM dwa.orders" --output orders.csv --profile test
```

Use `--var name=value` or `--vars-file vars.json` for `${name}` parameters.
Output files are written atomically and are not overwritten unless `--force` is set.
`download --retry` only retries the token-authenticated file download. Export
creation is intentionally single-shot so a lost response cannot create duplicate exports.

## Security

The first release permits HTTP so private test servers can be used directly.
HTTP transports the Bearer API key without encryption. Use HTTPS before sending
credentials over an untrusted network. API keys are never accepted as command-line
arguments and are not written to shell output.
