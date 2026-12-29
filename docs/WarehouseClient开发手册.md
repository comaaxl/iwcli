# WarehouseClient 开发手册

`WarehouseClient` 是 `intelli-warehouse-cli` 包内置的 Python 客户端库。应用后端、脚本和内部工具可以用它访问 Warehouse `/api/v1`，不需要数据库连接串。

它和 `iwcli` 在同一个 Python 包内，版本同步发布。更新 `iwcli` 时，`WarehouseClient` 也会一起更新。两者使用同一套接口、鉴权、SQL 治理、RLS 和审计；区别是 `WarehouseClient` 面向 Python 代码，适合集成到你自己的程序里。

## 1. 安装

### 从公开仓库安装

在 Python 项目根目录执行：

```bash
uv add "intelli-warehouse-cli @ git+https://github.com/comaaxl/iwcli.git"
```

或使用 pip：

```bash
python -m pip install "intelli-warehouse-cli @ git+https://github.com/comaaxl/iwcli.git"
```

### 安装 wheel

```bash
uv add /path/to/intelli_warehouse_cli-0.2.17-py3-none-any.whl
```

或使用 pip：

```bash
python -m pip install /path/to/intelli_warehouse_cli-0.2.17-py3-none-any.whl
```

### 仓库内开发运行

```bash
git clone https://github.com/comaaxl/iwcli.git
cd iwcli
uv run python your_script.py
```

验证安装：

```python
from intelli_warehouse_cli.client import WarehouseClient

print(WarehouseClient)
```

## 2. 最小可用示例

```python
import os

from intelli_warehouse_cli.client import WarehouseClient

api_key = os.environ["WAREHOUSE_API_KEY"]

with WarehouseClient(
    base_url="http://warehouse.example.com",
    api_key=api_key,
) as client:
    result = client.query("SELECT 1 AS value")
    print(result)
```

先设置环境变量：

```bash
export WAREHOUSE_API_KEY="你的APIKey"
```

不要把 Key 写进 Python 字符串或提交到 Git。

## 3. 初始化参数

```python
WarehouseClient(
    base_url="http://warehouse.example.com",
    api_key=api_key,
    client_name="my-app",
    client_version="1.0.0",
    client_platform="my-platform",
    operator_no=None,
    operator_name=None,
    timeout=None,
    download_timeout=None,
    proxy=None,
)
```

| 参数 | 说明 |
|---|---|
| `base_url` | Warehouse 服务地址，末尾斜杠可有可无 |
| `api_key` | 个人 API Key |
| `client_name` | 审计中的应用名，建议每个应用固定一个 |
| `client_version` | 调用方版本，便于审计追踪 |
| `client_platform` | 调用方平台，默认自动识别 |
| `operator_no` | 实际操作者工号；真人账号可不传，虚拟账号必传 |
| `operator_name` | 实际操作者姓名，可选，仅用于审计展示 |
| `timeout` | 普通 API 请求超时；传 `None` 时使用环境变量/默认值 |
| `download_timeout` | 下载请求超时；传 `None` 时使用环境变量/默认值 |
| `proxy` | 可选显式 HTTP 代理；`None` 表示直连 |

默认读超时：

```text
普通 API 请求: 300 秒
下载请求:      1200 秒
```

可通过环境变量覆盖：

```bash
export WAREHOUSE_CLI_TIMEOUT=300
export WAREHOUSE_CLI_DOWNLOAD_TIMEOUT=1200
```

`client_name`、`client_version` 和 `client_platform` 会进入服务端审计 details，方便区分不同调用方。

`operator_no` 和 `operator_name` 会作为 `X-Warehouse-Operator-No` /
`X-Warehouse-Operator-Name` 发送给服务端，进入审计事件的
`operator_no` / `operator_name` 字段。它们不是身份认证，只用于审计记录。

非 ASCII 的 `operator_name` 会被客户端自动百分号编码，服务端解码后仍按原始姓名落审计。

规则：

- 真人账号可以不传 `operator_no`，服务端会默认记账号本人；
- 虚拟账号必须传 `operator_no`，否则请求会被拒绝；
- `operator_name` 可选，只用于审计展示；
- `client_name` 表示调用方应用，`operator_no` 表示实际操作者，两者不要混用。

### 代理策略

`WarehouseClient` 默认直连 Warehouse，不读取系统代理，也不读取
`HTTP_PROXY`、`HTTPS_PROXY` 或 `ALL_PROXY`。这样可以避免 Clash、FLClash
等本机代理软件错误接管内网请求。

如果部署环境必须通过 HTTP 代理访问 Warehouse，在构造函数中显式传入：

```python
client = WarehouseClient(
    base_url="http://warehouse.example.com",
    api_key=api_key,
    proxy="http://proxy.example.com:8080",
)
```

代理地址只支持 `http://` 和 `https://`。`proxy=None` 时会直接访问 `base_url`。
如果同时传入自定义 `transport` 和 `proxy`，`httpx` 会拒绝这种组合；自定义传输层通常
由测试框架或特殊网络集成使用。

## 4. 查看元数据

### 查看可用表

```python
tables = client.tables()
print(len(tables))
print(tables[0])
```

返回 `list[dict]`，常见字段包括：

- `schema`
- `table_name`
- `name_zh`
- `description`
- `domain`
- `notes`
- `example_sql`

### 查看字段

```python
columns = client.columns("dwa.ta_bsc_total_detail_d")
print(len(columns))
print(columns[0])
```

表名格式必须是 `schema.table_name`。

## 5. 普通查询

```python
result = client.query(
    "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000"
)
print(result["row_count"])
print(result["columns"])
print(result["rows"][0])
```

返回结构：

```python
{
    "columns": ["day_id", "platform"],
    "column_types": ["numeric", "character varying"],
    "rows": [[20261205, "数智化部"]],
    "row_count": 1,
    "max_rows": 500000,
    "truncated": False,
}
```

行数据是数组，顺序与 `columns` 一致：

```python
row = result["rows"][0]
value = dict(zip(result["columns"], row))
print(value["platform"])
```

类型约定：

- boolean 保持 `True` / `False`；
- bigint 和 numeric 用字符串保留精度；
- date/time 使用 ISO 8601 字符串；
- jsonb 返回 dict/list；
- 数组返回 Python list。

## 6. 参数化查询

SQL 使用 `${变量名}`，参数用 dict 传入。

```python
result = client.query(
    """
    SELECT *
    FROM dwa.ta_bsc_total_detail_d
    WHERE day_id = ${day_id}
    """,
    vars={"day_id": 20261205},
)
```

数组参数：

```python
result = client.query(
    """
    SELECT *
    FROM dwa.ta_bsc_total_detail_d
    WHERE platform = ANY(${platforms})
    """,
    vars={"platforms": ["数智化部", "智能安全事业群"]},
)
```

后端使用 psycopg 绑定参数，不会拼接 SQL。

## 7. 流式查询

```python
records = client.query_stream(
    "SELECT * FROM dwt.tt_hrm_perf_kpi_detail_d LIMIT 100000",
    query_id="my-app-query-001",
)

row_count = 0
for record in records:
    if record["type"] == "meta":
        columns = record["columns"]
    elif isinstance(record, list):
        row_count += 1
    elif record["type"] == "end":
        print(record["row_count"], record["truncated"])
    elif record["type"] == "error":
        raise RuntimeError(record["detail"])
```

记录顺序：

1. `{"type": "meta", ...}`
2. 与 `columns` 对齐的数组
3. `{"type": "end", ...}` 或 `{"type": "error", ...}`

`WarehouseClient` 会校验：

- 必须有 meta；
- 不能有多条 meta；
- 行宽度必须与 `columns` 一致；
- 必须有终止记录；
- 终止记录之后不能再有数据。

## 8. 取消查询

先给流式查询指定 `query_id`，需要取消时调用 `cancel()`。

```python
query_id = "my-app-query-001"

records = client.query_stream(
    "SELECT * FROM dwt.tt_hrm_perf_kpi_detail_d LIMIT 100000",
    query_id=query_id,
)

for record in records:
    if should_cancel(record):
        cancelled = client.cancel(query_id)
        print(f"cancelled={cancelled}")
        break
```

取消成功时：

- 服务端停止继续输出数据；
- 流会以 `error` 记录结束，`detail` 为 `query_cancelled`；
- 审计记录 `governance.cancelled`；
- 客户端调用方应按业务需要处理这个终止记录。

不要把别人的 `query_id` 传给自己的取消方法。服务端会校验查询归属，只能取消自己的查询。

## 9. 下载文件

推荐使用单请求直通下载：

```python
from pathlib import Path

client.download_stream(
    "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000",
    Path("bsc.csv"),
    file_format="csv",
)
```

带参数导出：

```python
client.download_stream(
    """
    SELECT *
    FROM dwa.ta_bsc_total_detail_d
    WHERE day_id = ${day_id}
    """,
    Path("bsc.csv"),
    file_format="csv",
    vars={"day_id": 20261205},
)
```

注意：

- `file_format` 支持 `csv`、`text` 和 `ndjson`；
- `download_stream()` 只发起一次 `POST /api/v1/download/stream`，服务端不落盘；
- 服务端按 gzip 增量压缩，`httpx` 自动解压后写入 `output_path`；
- 下载超时使用构造函数的 `download_timeout`（默认 1200 秒）；
- 需要原子写入时，先写同目录临时路径，成功后再原子替换目标文件。

兼容的两请求接口仍然保留：

```python
ticket = client.create_download(
    "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000",
    file_format="csv",
)
print(ticket["status"])  # stream_ready
print(ticket["row_count"], ticket["file_size"])  # 下载前均为 None
client.download_file(ticket["download_url"], Path("bsc.csv"))
```

`create_download()` 只创建一次性流式票据，不预先生成文件；`download_file()`
消费该票据并透明解压 gzip，`url` 必须与 `base_url` 同源。

## 10. 错误处理

```python
from intelli_warehouse_cli.errors import ApiError, StreamProtocolError

try:
    result = client.query("SELECT * FROM public.nowhere")
except ApiError as exc:
    print(exc.status)
    print(exc.code)
    print(exc.detail)
    print(exc.request_id)
    print(exc.retryable)
except StreamProtocolError as exc:
    print(exc.detail)
    print(exc.code)
```

常用错误字段：

| 字段 | 说明 |
|---|---|
| `status` | HTTP 状态码 |
| `code` | 服务端稳定错误码 |
| `detail` | 人能读懂的错误说明 |
| `request_id` | 用于查审计和服务端日志 |
| `retryable` | 是否适合重试 |

常见错误：

| code | 处理 |
|---|---|
| `invalid_api_key` | 检查 API Key，必要时重新生成 |
| `api_key_expired` | 续期或重新生成 Key |
| `sql_not_readonly` | 只执行 SELECT/WITH |
| `table_not_allowed` | 先调用 `tables()` 查看可用表 |
| `concurrency_exceeded` | 稍后重试或降低并发 |
| `stream_failed` | 查看终止 `error` 记录 |
| `stream_incomplete` | 流没有正常终止，不要使用部分数据当完整结果 |

## 11. 关闭客户端

推荐使用 `with`：

```python
with WarehouseClient(base_url=base_url, api_key=api_key) as client:
    client.tables()
```

手动管理时必须关闭：

```python
client = WarehouseClient(base_url=base_url, api_key=api_key)
try:
    client.tables()
finally:
    client.close()
```

## 12. 审计和安全

- 审计通道固定为 `cli_client`。
- 请求会记录客户端名称、版本、平台和 delivery mode。
- API Key、本地文件路径和结果行不会写入审计 details。
- `WarehouseClient` 不写门户行为事件。
- 不要把 Key 写入代码、日志、异常信息或配置文件。
- 测试环境 HTTP 只适合可信内网；生产跨不可信网络前应使用 HTTPS。
- 个人 Key 不适合长期共享给多个系统；后续如需服务账号，应先走新的权限和账号方案。

## 13. 常见问题

### 查询结果为什么是数组，不是字典？

这是紧凑传输格式。先取 `columns`，再用 `dict(zip(columns, row))` 转成字典。

### bigint 为什么是字符串？

JavaScript 和部分 JSON 处理器无法安全表示超过 2^53 的整数。字符串可以保留完整精度。

### 流式查询能重试吗？

已经输出数据的流不要自动重试。业务代码可以在确认没有消费数据后重新发起查询；如果已经消费了部分数据，应终止本轮处理并让上层决定是否重新开始。

### 下载失败可以重试吗？

`download_stream()` 重试会重新发起整个单请求，可能重新执行数据库查询；业务代码应在
确认失败可重试且能接受重复查询时再重试。两请求兼容接口不要自动重试
`create_download()`，否则可能生成多个未使用票据。

### 浏览器能访问，为什么客户端还要单独配置代理？

浏览器、`curl`、Python `httpx` 对系统代理和代理例外规则的实现并不一致。
`WarehouseClient` 现在固定默认直连，因此浏览器或代理软件是否读取系统代理，
不再影响客户端访问 Warehouse。确需代理时必须通过 `proxy` 参数显式指定。

## 14. 所有可用方法

### 方法速览

| 方法 | 对应服务端接口 | 返回 |
|---|---|---|
| `WarehouseClient(...)` | 无，创建本地连接 | `WarehouseClient` |
| `tables()` | `GET /api/v1/tables` | `list[dict]` |
| `columns(table)` | `GET /api/v1/tables/{schema}.{table}/columns` | `list[dict]` |
| `query(sql, *, vars=None, query_id=None)` | `POST /api/v1/query` | `dict` |
| `query_stream(sql, *, vars=None, query_id=None)` | `POST /api/v1/query/stream` | `Iterator[Any]` |
| `cancel(query_id)` | `POST /api/v1/query/cancel` | `bool` |
| `download_stream(sql, output_path, *, file_format="csv", vars=None)` | `POST /api/v1/download/stream` | `None` |
| `create_download(sql, *, file_format="csv", vars=None)` | `POST /api/v1/download` | 一次性票据 `dict`（`status="stream_ready"`） |
| `download_file(url, output_path)` | `GET /portal/download/{token}` | `None`（兼容票据/旧文件） |
| `close()` | 无，关闭本地连接 | `None` |

### 构造函数

```python
WarehouseClient(
    *,
    base_url: str,
    api_key: str,
    client_name: str = "iwcli",
    client_version: str = __version__,
    client_platform: str = detect_client_platform(),
    operator_no: str | None = None,
    operator_name: str | None = None,
    timeout: float | httpx.Timeout | None = None,
    download_timeout: float | httpx.Timeout | None = None,
    proxy: str | None = None,
    transport: httpx.BaseTransport | None = None,
)
```

| 参数 | 说明 |
|---|---|
| `base_url` | Warehouse 服务地址，必填 |
| `api_key` | 个人 API Key，必填 |
| `client_name` | 审计中的应用名，默认 `iwcli` |
| `client_version` | 调用方版本，默认使用当前包版本 |
| `client_platform` | 调用方平台，默认自动识别 |
| `operator_no` | 实际操作者工号；真人账号可不传，虚拟账号必传 |
| `operator_name` | 实际操作者姓名，可选，仅用于审计展示 |
| `timeout` | 普通 API 请求超时；`None` 时使用默认值或环境变量 |
| `download_timeout` | 下载请求超时；`None` 时使用默认值或环境变量 |
| `proxy` | 显式 HTTP 代理；`None` 时直连，默认不读取系统或环境代理 |
| `transport` | 自定义 `httpx` transport，通常用于测试或特殊网络场景 |

### tables()

```python
def tables(self) -> list[dict[str, Any]]: ...
```

查看当前用户可用表，返回 `list[dict]`。每条记录包含 `schema`、`table_name`、`name_zh` 等元数据字段。

### columns(table)

```python
def columns(self, table: str) -> list[dict[str, Any]]: ...
```

查看指定表的字段，`table` 格式必须是 `schema.table_name`。返回 `list[dict]`。

### query(sql, *, vars=None, query_id=None)

```python
def query(
    self,
    sql: str,
    *,
    vars: Mapping[str, Any] | None = None,
    query_id: str | None = None,
) -> dict[str, Any]: ...
```

执行一次普通查询。

| 参数 | 说明 |
|---|---|
| `sql` | 只读 SQL 语句 |
| `vars` | `${变量名}` 参数化变量，支持字符串、数字、布尔、`None` 和数组 |
| `query_id` | 可选查询 ID，用于取消和审计关联；不传时客户端不会自动生成 |

返回紧凑结果字典，包含 `columns`、`column_types`、`rows`、`row_count`、`max_rows`、`truncated`。

### query_stream(sql, *, vars=None, query_id=None)

```python
def query_stream(
    self,
    sql: str,
    *,
    vars: Mapping[str, Any] | None = None,
    query_id: str | None = None,
) -> Iterator[Any]: ...
```

执行流式查询，返回 NDJSON 记录迭代器。记录顺序为 meta 记录、数据数组、终止 `end` 或 `error` 记录。客户端会校验 meta、行宽和终止记录。

| 参数 | 说明 |
|---|---|
| `sql` | 只读 SQL 语句 |
| `vars` | `${变量名}` 参数化变量 |
| `query_id` | 可选查询 ID；需要取消流时必须显式传入 |

### cancel(query_id)

```python
def cancel(self, query_id: str) -> bool: ...
```

取消指定查询，返回是否成功取消。只能取消当前身份拥有的查询。

### download_stream(sql, output_path, *, file_format="csv", vars=None)

```python
def download_stream(
    self,
    sql: str,
    output_path: Path,
    *,
    file_format: str = "csv",
    vars: Mapping[str, Any] | None = None,
) -> None: ...
```

执行受治理的查询并把服务端直通流写入本地 `output_path`。服务端 gzip 会由 `httpx`
自动解压；`file_format` 支持 `csv`、`text`、`ndjson`。该方法直接写入目标路径，
不负责原子替换；CLI 使用临时文件 + 原子替换。

### create_download(sql, *, file_format="csv", vars=None)

```python
def create_download(
    self,
    sql: str,
    *,
    file_format: str = "csv",
    vars: Mapping[str, Any] | None = None,
) -> dict[str, Any]: ...
```

创建一次性流式票据，返回 `status="stream_ready"`、`download_url`、`row_count=None`、
`file_size=None`、`format`、`expires_in`、`message`。此调用不执行数据库导出、不落盘；
真正的查询在随后 GET `download_url` 时执行。

### download_file(url, output_path)

```python
def download_file(self, url: str, output_path: Path) -> None: ...
```

消费一次性票据（或兼容旧文件 token），把服务端流透明解压并写入 `output_path`。
`url` 必须来自 `create_download()` 或服务端返回值，且与 `base_url` 同源。该方法
直接写入 `output_path`，不负责原子替换和重试。

### close()

```python
def close(self) -> None: ...
```

关闭底层 HTTP 连接。推荐使用 `with WarehouseClient(...) as client:`，离开上下文时自动关闭。
