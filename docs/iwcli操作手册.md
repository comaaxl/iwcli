# iwcli 操作手册

`iwcli` 是智能数仓的命令行工具。它不直接连接 PostgreSQL，只通过 Warehouse `/api/v1` 接口取数，因此会继续使用你的个人 API Key、SQL 白名单、RLS 行级权限和审计。

这份手册面向第一次使用的同学：按顺序复制命令即可完成登录、查表、查询、导出和退出。

## 1. 准备工作

开始前需要三样东西：

1. 智能数仓账号，且账号未被禁用。
2. 个人 API Key。
3. 服务地址。

获取 API Key：

1. 用浏览器打开智能数仓管理后台。
2. 登录后进入左侧「MCP 配置」。
3. 复制当前 API Key；如果 Key 已过期或失效，点击「重新生成 API Key」。

API Key 是个人凭据，不要发到群里、写进代码或提交到 Git。

未指定 `--profile` 时默认使用 `prod`。

默认服务地址：

| Profile | 默认地址 | 适用 |
|---|---|---|
| `dev` | `http://127.0.0.1:8000` | 本机开发服务 |
| `test` | 未设置 | 测试环境 |
| `prod` | 未设置 | 生产环境 |

三个 profile 的地址都可以改成你们自己的环境：

```bash
iwcli profile set dev http://127.0.0.1:8000
iwcli profile set test https://你的测试环境地址
iwcli profile set https://你的生产地址
iwcli profile list
```

`profile set` 省略 profile 名称时默认设置 `prod`。

这些配置会保存到本机配置目录下的 `config.json`。也可以临时覆盖当前 profile，环境变量优先级最高：

```bash
export WAREHOUSE_BASE_URL="https://你的生产地址"
```

### 代理配置

`iwcli` 的 Warehouse 请求默认直连，不读取 macOS 系统代理，也不读取
`HTTP_PROXY`、`HTTPS_PROXY` 或 `ALL_PROXY`。因此开启 FLClash 等系统代理软件时，
不需要为了让 `iwcli` 访问内网而关闭代理。

需要显式经过代理时，可以为单个 profile 保存一个 HTTP 代理：

```bash
iwcli profile set prod https://你的生产地址 --proxy http://proxy.example.com:8080
iwcli profile list
```

恢复默认直连：

```bash
iwcli profile set prod https://你的生产地址 --no-proxy
```

也可以只对一次命令使用代理，或强制直连：

```bash
iwcli tables --profile prod --proxy http://proxy.example.com:8080
iwcli query run --profile prod --no-proxy --sql "SELECT 1"
```

Warehouse 请求的代理优先级从高到低为：

1. 命令级 `--proxy` 或 `--no-proxy`；
2. `WAREHOUSE_PROXY` 环境变量；
3. profile 中保存的代理；
4. 默认直连。

`--proxy` 和 `--no-proxy` 不能同时使用。代理地址只支持 `http://` 和 `https://`。

临时使用环境变量：

```bash
export WAREHOUSE_PROXY="http://proxy.example.com:8080"
iwcli tables --profile prod
unset WAREHOUSE_PROXY
```

`iwcli update --check` 属于外部网络请求，仍按普通 HTTP 客户端的系统/环境代理规则执行，
不受 Warehouse 默认直连策略影响。

### 超时配置

普通查询和元数据请求默认读超时 300 秒，下载默认读超时 1200 秒。
连接、写入和连接池超时分别固定为 10、60、10 秒。

```bash
export WAREHOUSE_CLI_TIMEOUT=300
export WAREHOUSE_CLI_DOWNLOAD_TIMEOUT=1200
```

`WAREHOUSE_CLI_TIMEOUT` 只影响普通 API 请求；`WAREHOUSE_CLI_DOWNLOAD_TIMEOUT`
只影响 `iwcli download` 的直通下载请求。`query stream` 只要持续收到数据，
总时长可以超过读超时。

## 2. 安装和验证

### 方式一：一条命令安装（推荐）

普通用户直接执行：

```bash
uv tool install "git+https://github.com/comaaxl/iwcli.git"
iwcli --version
```

`uv` 会自动下载源码、创建独立工具环境并安装 `iwcli`。以后需要覆盖安装最新版本时执行：

```bash
uv tool install --force "git+https://github.com/comaaxl/iwcli.git"
```

如果本机还没有 `uv`，先运行：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

安装完成后新开一个终端，或按安装提示把 `uv` 的 bin 目录加入 `PATH`。

### 方式二：安装 wheel

从发布包中找到 wheel 文件，例如：

```text
intelli_warehouse_cli-0.1.0-py3-none-any.whl
```

wheel 是构建产物，仓库不提交 `dist/`。发布前在仓库根目录执行 `make build` 或
`uv build --wheel`，会生成当前版本的 wheel 文件。

安装：

```bash
uv tool install /path/to/intelli_warehouse_cli-0.1.0-py3-none-any.whl
```

验证：

```bash
iwcli --version
```

### 方式三：安装平台包

下载对应平台的压缩包后，按包内说明执行：

```bash
./install.sh
```

Windows 使用：

```powershell
.\install.ps1
```

### 方式四：源码运行

克隆公开仓库后，在仓库根目录执行：

```bash
git clone https://github.com/comaaxl/iwcli.git
cd iwcli
uv run iwcli --version
```

后续示例默认已安装 `iwcli`。如果使用源码运行，把命令里的 `iwcli` 换成 `uv run iwcli`。

## 3. 五分钟完成第一次查询

### 第一步：登录测试环境

```bash
iwcli auth login --profile prod
```

系统会提示输入 API Key。输入时不会回显，粘贴后按回车。

### 第二步：确认登录状态

```bash
iwcli auth status --profile prod
```

正常输出类似：

```text
Authenticated for profile prod via keyring
```

### 第三步：查看可用表

```bash
iwcli tables --profile prod
```

如果安装了 `jq`，只看表名和中文名：

```bash
iwcli tables --profile prod | jq -r '.[] | "\(.schema).\(.table_name) \(.name_zh)"'
```

### 第四步：执行第一条查询

```bash
iwcli query run \
  --profile prod \
  --format table \
  --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 100"
```

能看到表格结果，说明登录、权限、SQL 治理和取数链路都通了。

### 第五步：退出登录

```bash
iwcli auth logout --profile prod
```

## 4. 登录、状态和退出

### 登录

交互式输入 Key：

```bash
iwcli auth login --profile prod
```

如果该环境需要显式代理：

```bash
iwcli auth login --profile prod --proxy http://proxy.example.com:8080
```

脚本中从环境变量读取 Key：

```bash
printf '%s\n' "$WAREHOUSE_API_KEY" | iwcli auth login --profile prod --stdin
```

### 查看状态

```bash
iwcli auth status --profile prod
```

输出只显示凭据来源，不会显示 Key 原文。

### 退出

```bash
iwcli auth logout --profile prod
```

每个 profile 都各自保存一份 API Key，互不共享。`--profile prod` 的退出只会删除 `prod` 的凭据，`dev` 和 `prod` 如果登录过会保持登录状态不变。

### 免登录方式

如果不想保存 Key，可以直接使用环境变量：

```bash
export WAREHOUSE_API_KEY="你的APIKey"
iwcli tables
```

凭据查找顺序：

1. `WAREHOUSE_API_KEY` 环境变量；
2. 当前 profile 的系统密钥链；
3. 权限为 0600 的本地配置文件。

## 5. 查看表和字段

### 查看所有可用表

```bash
iwcli tables --profile prod
```

输出是 JSON 数组，每项包含表名、中文名、描述、主题域和示例 SQL 等字段。

终端里想看人类友好的表格：

```bash
iwcli tables --profile prod --format table
```

导出到文件：

```bash
iwcli tables --profile prod --format json --output tables.json
iwcli tables --profile prod --format table --output tables.txt
```

`tables` 默认始终输出 `json`，方便脚本解析；只有显式传 `--format table` 时才显示表格。目标文件已存在时同样需要 `--force` 才能覆盖。

查看第一张表摘要：

```bash
iwcli tables --profile prod | jq '.[0]'
```

### 查看某张表的字段

```bash
iwcli columns dwa.ta_bsc_total_detail_d --profile prod
```

终端里想看人类友好的字段表：

```bash
iwcli columns dwa.ta_bsc_total_detail_d --profile prod --format table
```

导出到文件：

```bash
iwcli columns dwa.ta_bsc_total_detail_d --profile prod --format json --output columns.json
iwcli columns dwa.ta_bsc_total_detail_d --profile prod --format table --output columns.txt
```

和 `tables` 一样，默认输出 JSON；只有显式传 `--format table` 才显示表格。

查看前三个字段：

```bash
iwcli columns dwa.ta_bsc_total_detail_d --profile prod | jq '.[0:3]'
```

输出包含字段名、类型、中文注释、是否可空、是否分区字段等信息。

## 6. 查询数据：query run

### 基本命令

```bash
iwcli query run --profile prod --sql "SELECT 1 AS value"
```

### 指定输出格式

支持四种格式：

```bash
iwcli query run --profile prod --format table --sql "SELECT 1 AS value"
iwcli query run --profile prod --format json --sql "SELECT 1 AS value"
iwcli query run --profile prod --format ndjson --sql "SELECT 1 AS value"
iwcli query run --profile prod --format csv --sql "SELECT 1 AS value"
```

规则：

- 默认始终输出 `ndjson`，便于应用和脚本稳定解析；
- 需要人类查看时才显式传 `--format table`；
- `--format json` 输出单对象，适合一次拿完整结果；
- `--format csv` 输出表格数据；文本字段会加引号，避免 Excel 把长 ID 显示成科学计数法；
- 显式传 `--format` 时以传参为准。

`table` 会自动适应终端宽度：列少时显示带分隔线的横向表格；列很多或单列内容很宽时，会改成按行转置的「字段 / 值」纵向展示。单元格内容会折叠换行，不再用省略号截断。

### 查询真实表

```bash
iwcli query run \
  --profile prod \
  --format table \
  --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 100"
```

### 从 SQL 文件查询

创建 `query.sql`：

```sql
SELECT
    day_id,
    platform,
    prod_dept,
    indicator_name,
    achieved_value,
    score
FROM dwa.ta_bsc_total_detail_d
WHERE day_id = ${day_id}
ORDER BY platform, indicator_name;
```

执行：

```bash
iwcli query run \
  --profile prod \
  --file query.sql \
  --var day_id=20261205
```

### 从标准输入查询

```bash
cat query.sql | iwcli query run --stdin --profile prod
```

### 保存到文件

保存 CSV：

```bash
iwcli query run \
  --profile prod \
  --format csv \
  --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000" \
  --output bsc.csv
```

`--format csv` 配合 `--output` 写入文件时，会在文件开头加上 UTF-8 BOM，方便 Excel 直接打开时正确识别中文。直接输出到终端或管道时不会加 BOM，避免影响后续文本处理。

CSV 默认会把文本字段写成带引号的文本，像 `exp_serial_number`、`product_id` 这类长数字字符串就不会被 Excel 转成科学计数法。无需额外参数。

保存 JSON：

```bash
iwcli query run \
  --profile prod \
  --format json \
  --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000" \
  --output bsc.json
```

目标文件已存在时会拒绝覆盖。确认要覆盖时加 `--force`：

```bash
iwcli query run \
  --profile prod \
  --format csv \
  --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000" \
  --output bsc.csv \
  --force
```

## 7. 参数化查询

SQL 中使用 `${变量名}`，命令行传值。后端会用 psycopg 参数绑定，不会拼接 SQL。

### 单个参数

```bash
iwcli query run \
  --profile prod \
  --file query.sql \
  --var day_id=20261205
```

### 多个参数

```bash
iwcli query run \
  --profile prod \
  --file query.sql \
  --var day_id=20261205 \
  --var platform=数智化部
```

### 使用 JSON 参数文件

创建 `vars.json`：

```json
{
  "day_id": 20261205,
  "platforms": ["数智化部", "智能安全事业群"],
  "only_last_day": true
}
```

执行：

```bash
iwcli query run \
  --profile prod \
  --file query.sql \
  --vars-file vars.json
```

说明：

- `--var` 传进去的值按字符串处理；
- `--vars-file` 保留 JSON 类型，例如 number、boolean、null、数组和字符串；
- 数组适合配合 `= ANY(${变量})` 使用。

## 8. 流式查询：query stream

流式查询适合大结果集。它边查边输出 NDJSON，不会先在客户端攒完整结果。

输出到屏幕：

```bash
iwcli query stream \
  --profile prod \
  --sql "SELECT * FROM dwt.tt_hrm_perf_kpi_detail_d LIMIT 100000"
```

输出到文件：

```bash
iwcli query stream \
  --profile prod \
  --sql "SELECT * FROM dwt.tt_hrm_perf_kpi_detail_d LIMIT 100000" \
  --output kpi.ndjson
```

指定 query id：

```bash
iwcli query stream \
  --profile prod \
  --query-id my-kpi-query-001 \
  --sql "SELECT * FROM dwt.tt_hrm_perf_kpi_detail_d LIMIT 100000" \
  --output kpi.ndjson
```

NDJSON 记录顺序：

1. meta 记录：列名、类型和行数上限；
2. 数据记录：与 `columns` 对齐的数组；
3. 终止记录：`end` 表示成功，`error` 表示失败。

记录之间只以 LF（`\n`）分隔。字段值里的 `U+0085`、`U+2028`、`U+2029`
等 Unicode 行分隔符不会被当成换行，`iwcli` 会把它作为一个完整 JSON
字符串解析；服务端和 `iwcli` 写入的 NDJSON 输出也会转义这些字符，方便
其他按行切分或使用 `splitlines()` 的客户端消费。

示例：

```text
{"type":"meta","columns":["id","amount"],...}
["9007199254740993","120.50"]
{"type":"end","row_count":1,"truncated":false}
```

查询执行中按 `Ctrl-C`，CLI 会调用取消接口并退出。已开始输出的流不会自动重试。

## 9. 下载文件：download

`download` 通过单请求直通接口下载：

1. CLI 调用 `POST /api/v1/download/stream`，服务端从 PostgreSQL 直接流向 HTTP 响应；
2. 服务端按客户端的 `Accept-Encoding` 增量 gzip，`httpx` 透明解压；
3. CLI 先写本地临时文件，成功后原子替换目标路径，默认拒绝覆盖。

数据不会在项目服务器留存文件；CSV 解压后带 UTF-8 BOM，TEXT 无 BOM，NDJSON 保留
meta/行/end 记录。

导出 CSV：

```bash
iwcli download \
  --profile prod \
  --sql "SELECT * FROM dwt.tt_sales_order_contract_d where day_id=20261208 LIMIT 1000" \
  --output contracts.csv
```

导出 text：

```bash
iwcli download \
  --profile prod \
  --format text \
  --sql "SELECT * FROM dwt.tt_sales_order_contract_d where day_id=20261208 LIMIT 1000" \
  --output contracts.txt
```

导出 NDJSON：

```bash
iwcli download \
  --profile prod \
  --format ndjson \
  --sql "SELECT * FROM dwt.tt_sales_order_contract_d where day_id=20261208 LIMIT 1000" \
  --output contracts.ndjson
```

从 SQL 文件导出：

```bash
iwcli download \
  --profile prod \
  --file query.sql \
  --var day_id=20261205 \
  --output result.csv
```

显式重试整个直通下载请求：

```bash
iwcli download \
  --profile prod \
  --retry 3 \
  --sql "SELECT * FROM dwt.tt_sales_order_contract_d LIMIT 1000" \
  --output contracts.csv
```

`--retry` 会重新发起整个下载请求，因此在服务端可能重新执行数据库查询；仅在网络
错误、429 或临时 5xx 时重试，认证、SQL 语法、白名单和权限错误不会重试。

## 10. 重试、补全和版本

### 查询重试

```bash
iwcli query run \
  --profile prod \
  --retry 3 \
  --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 1000"
```

只重试网络错误、429 和临时 5xx。认证、SQL 语法、白名单和权限错误不会重试。

### 安装命令补全

```bash
iwcli --install-completion
```

### 查看补全脚本

```bash
iwcli completion bash
iwcli completion zsh
iwcli completion fish
iwcli completion powershell
```

### 检查更新

```bash
iwcli update --check
```

如果没有配置 `WAREHOUSE_CLI_UPDATE_URL`，会提示未配置，不会自动升级。

### 查看版本

```bash
iwcli --version
```

## 11. 常见错误和处理

| 现象 | 可能原因 | 处理 |
|---|---|---|
| `Not authenticated for profile prod` | 没登录或 Key 为空 | 执行 `iwcli auth login --profile prod` |
| `invalid_api_key` | Key 错误、过期或已重置 | 到 Web 端重新生成 Key |
| `api_key_expired` | Key 超过有效期 | 到 Web 端续期或重新生成 |
| `sql_not_readonly` | SQL 不是只读查询 | 只使用 SELECT 或 WITH 查询 |
| `table_not_allowed` | 表不在你的白名单 | 先执行 `iwcli tables` 查看可用表 |
| `network_error` | 地址、代理或防火墙问题 | 默认直连；确认 profile 地址，必要时检查显式 `--proxy`/`WAREHOUSE_PROXY` |
| `file_exists` | 输出文件已存在 | 换文件名或确认后加 `--force` |
| 流式输出后退出码非 0 | 流中途失败或被取消 | 查看最后的 `error` 记录和 request id |

## 12. 安全和审计

- API Key 不要共享；泄露后立即在 Web 端重新生成。
- 当前测试环境使用 HTTP，只适合可信内网；跨不可信网络前必须使用 HTTPS。
- 不要把 Key 写进 shell 历史、代码、日志或文档。
- CLI 所有请求都会走统一闸门、SQL 白名单、RLS 和审计。
- 审计通道是 `cli_client`，不会写门户行为事件。

## 13. 快速命令速查

```bash
iwcli auth login --profile prod
iwcli auth status --profile prod
iwcli auth logout --profile prod
iwcli tables --profile prod
iwcli columns dwa.ta_bsc_total_detail_d --profile prod
iwcli query run --profile prod --sql "SELECT 1 AS value"
iwcli query run --profile prod --file query.sql --var day_id=20261205
iwcli query stream --profile prod --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 10000"
iwcli download --profile prod --sql "SELECT * FROM dwa.ta_bsc_total_detail_d LIMIT 100" --output result.csv
iwcli tables --profile prod --no-proxy
iwcli tables --profile prod --proxy http://proxy.example.com:8080
```

## 14. 附录：所有可用命令

### 全局命令

| 命令 | 作用 | 对应服务端接口 |
|---|---|---|
| `iwcli --version` | 查看 CLI 版本 | 无，本地版本信息 |
| `iwcli --install-completion` | 安装当前 shell 补全 | 无，本地写入 shell 配置 |
| `iwcli --show-completion` | 查看当前 shell 补全脚本 | 无，本地输出 |
| `iwcli completion [bash\|zsh\|fish\|powershell]` | 查看指定 shell 补全脚本 | 无，本地输出 |
| `iwcli version` | 查看 CLI 版本 | 无，本地版本信息 |

### 认证

| 命令 | 作用 | 对应服务端接口 | 常用选项 |
|---|---|---|---|
| `iwcli auth login` | 登录并保存 API Key | `GET /api/v1/tables`（仅用于验证 Key） | `--profile`、`--stdin`、`--proxy`、`--no-proxy`、`--operator-no`、`--operator-name` |
| `iwcli auth status` | 查看当前凭据来源 | 无，仅读取本地凭据 | `--profile` |
| `iwcli auth logout` | 删除指定 profile 凭据 | 无，仅删除本地凭据 | `--profile` |

### 元数据

| 命令 | 作用 | 对应服务端接口 | 常用选项 |
|---|---|---|---|
| `iwcli tables` | 查看可用表 | `GET /api/v1/tables` | `--profile`、`--format json\|table`、`--output`、`--force`、`--proxy`、`--no-proxy`、`--operator-no`、`--operator-name` |
| `iwcli columns <table>` | 查看表字段 | `GET /api/v1/tables/{schema}.{table}/columns` | 同上 |

### 查询

| 命令 | 作用 | 对应服务端接口 | 常用选项 |
|---|---|---|---|
| `iwcli query run` | 执行一次查询 | `POST /api/v1/query` | `--sql`、`--file`、`--stdin`、`--format json\|ndjson\|csv\|table`、`--var`、`--vars-file`、`--query-id`、`--retry`、`--output`、`--force`、`--profile`、`--proxy`、`--no-proxy`、`--operator-no`、`--operator-name` |
| `iwcli query stream` | 流式查询大结果集 | `POST /api/v1/query/stream`；Ctrl-C 时 `POST /api/v1/query/cancel` | `--sql`、`--file`、`--stdin`、`--var`、`--vars-file`、`--query-id`、`--output`、`--force`、`--profile`、`--proxy`、`--no-proxy`、`--operator-no`、`--operator-name` |

### 下载

| 命令 | 作用 | 对应服务端接口 | 常用选项 |
|---|---|---|---|
| `iwcli download` | 单请求直通流下载（gzip 透明解压，本地原子写入） | `POST /api/v1/download/stream` | `--output`（必填）、`--sql`、`--file`、`--stdin`、`--format csv\|text\|ndjson`、`--var`、`--vars-file`、`--retry`、`--force`、`--profile`、`--proxy`、`--no-proxy`、`--operator-no`、`--operator-name` |

### 虚拟账号操作者

`iwcli` 支持为请求附带实际操作者信息：

```bash
iwcli query run --profile prod \
  --operator-no E009 \
  --operator-name 张三 \
  --sql "SELECT 1"
```

规则：

- 真人账号可以不传 `--operator-no`，服务端会默认记录账号本人；
- 虚拟账号必须传 `--operator-no`，否则请求会被拒绝；
- `--operator-name` 可选，仅用于审计展示；
- `--operator-no` 表示实际操作者，不是 `client_name` 那种调用方应用名。

`--operator-name` 支持中文；CLI 会自动做传输编码，服务端仍按原始姓名记录审计。

### Profile 与更新

| 命令 | 作用 | 对应服务端接口 | 常用选项 |
|---|---|---|---|
| `iwcli profile list` | 查看 profile 地址 | 无，仅读取本地配置 | 无 |
| `iwcli profile set [name] <base_url>` | 设置 profile 地址、代理或恢复直连；省略 name 默认 `prod` | 无，仅修改本地配置 | `--proxy`、`--no-proxy` |
| `iwcli update --check` | 检查新版本 | 无 Warehouse 接口；如配置更新源，则访问外部更新地址 | 无 |

### 输出格式一览

| 命令 | 默认格式 | 可选格式 |
|---|---|---|
| `iwcli tables` | `json` | `json`、`table` |
| `iwcli columns` | `json` | `json`、`table` |
| `iwcli query run` | `ndjson` | `json`、`ndjson`、`csv`、`table` |
| `iwcli query stream` | `ndjson`（固定） | 无 |
| `iwcli download` | `csv` | `csv`、`text`、`ndjson` |
