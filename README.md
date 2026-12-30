# asiainfo/iwcli

`iwcli` 通过 Warehouse `/api/v1` 接口访问数仓，不直接连接 PostgreSQL。

使用文档：

- 小白上手和全部命令示例：`docs/iwcli操作手册.md`
- Python 客户端开发指南：`docs/WarehouseClient开发手册.md`

## 推荐安装

```bash
uv tool install "git+https://github.com/comaaxl/iwcli.git"
iwcli --version
```

本机还没有安装 `uv` 时，先执行：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 源码安装

```bash
git clone https://github.com/comaaxl/iwcli.git
cd iwcli
make install
```

## Profile

未指定 `--profile` 时默认使用 `prod`。`dev` 默认指向本机 `http://127.0.0.1:8000`；`test` 和 `prod` 默认未设置地址，需要先配置：

```bash
iwcli profile set dev http://127.0.0.1:8000
iwcli profile set test https://你的测试环境地址
iwcli profile set https://你的生产地址
iwcli profile list
```

`profile set` 省略 profile 名称时默认设置 `prod`。

也可以临时用 `WAREHOUSE_BASE_URL` 覆盖当前 profile，优先级高于配置文件。

## 超时配置

普通查询和元数据请求默认读超时 300 秒，下载默认读超时 1200 秒。
连接、写入和连接池超时分别固定为 10、60、10 秒。

```bash
export WAREHOUSE_CLI_TIMEOUT=300
export WAREHOUSE_CLI_DOWNLOAD_TIMEOUT=1200
```

`WAREHOUSE_CLI_TIMEOUT` 只影响普通 API 请求；`WAREHOUSE_CLI_DOWNLOAD_TIMEOUT`
只影响 `iwcli download` 的文件下载请求。流式查询总时长不受读超时限制，
只要每次读取都持续拿到数据。

## 基础用法

```bash
iwcli auth login --profile test
iwcli tables --profile test
iwcli tables --profile test --format table
iwcli tables --profile test --format json --output tables.json
iwcli columns dwa.orders --profile test
iwcli query run --sql "SELECT 1" --profile test
cat query.sql | iwcli query run --stdin --profile test
iwcli query stream --sql "SELECT * FROM dwa.orders" --profile test
iwcli download --sql "SELECT * FROM dwa.orders" --output orders.csv --profile test
```

使用 `--var name=value` 或 `--vars-file vars.json` 传入 `${name}` 参数。
输出文件先写临时文件，成功后原子改名；默认拒绝覆盖，需 `--force` 才覆盖。
`download` 通过单请求直通接口接收 gzip 压缩流，由 `httpx` 透明解压后写入本地；
`download --retry` 会重新发起整个单请求，因此可能重新执行数据库查询。

## 安全

第一版允许 HTTP，仅适用于可信内网。HTTP 会明文传输 Bearer API Key；
跨不可信网络前必须先部署 HTTPS。API Key 不接受命令行位置参数，也不会输出到 shell。
