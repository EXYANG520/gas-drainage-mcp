# gas-drainage-mcp

**钻孔群瓦斯抽采动态监测-数字孪生-智能诊断调控** 系统的 MCP Server（Model Context Protocol）。
把本系统后端的只读 / dry-run 接口暴露成 MCP tools，让 Claude Desktop / Claude Code / Cursor /
Cline / Continue 等支持 MCP 的 AI 客户端可以直接调用。

- **零第三方依赖**：只用 Python 3.9+ 标准库（`urllib/json`），不需要 `pip install`
- **stdio 传输**：新起进程按行 JSON-RPC（MCP 标准 stdio transport）
- **安全默认**：只暴露只读与 dry-run 工具，**不提供写阀工具**（`/api/control/apply` 不在本 server 中）

> 本仓库只是 MCP 包装层；真正的业务后端（FastAPI + 标定面/诊断/寻优/模拟器/MATLAB 引擎）
> 需要另外运行。本 server 默认连 `http://127.0.0.1:8000`。

## 前置条件

1. Python 3.9+（Windows 推荐项目 tes 环境：`D:\anaconda\envs\tes\python.exe`）
2. 项目后端已启动（`http://127.0.0.1:8000`）：
   - 典型顺序：`python plc_simulator.py <种子>` → `cd backend && python run.py` → `cd frontend && npm run dev`
3. 若后端不在本机/端口不同：设置环境变量 `GAS_API_BASE=http://<host>:<port>` 或
   启动参数 `--base-url http://<host>:<port>`

## DeepSeek Harness (DSH) 插件直接安装

本仓库同时是一个 **DeepSeek Harness bundle 插件**（`package.json` 的 `dsh.bundle.patch` 指向
`cordis.patch.yml`）。插件本身是一个薄承载器：

- 挂载 DSH 内置 `@deepseek-ai/dsh-mcp-client` → 用 Python 启动本包内 `gas_mcp.py`（stdio MCP）；
- 挂载 DSH 内置 `@deepseek-ai/dsh-skill-filesystem` → 引入 `skills/gas-drainage/SKILL.md`（等价于 Skill）。

安装（DSH 桌面端）：
- 左侧 **插件 → 添加插件**，填 `github:EXYANG520/gas-drainage-mcp`（或本地解压目录 / tgz）；
- 或命令行：`dsh plugin --profile desktop add github:EXYANG520/gas-drainage-mcp`
- 安装后**重启 DeepSeek Harness**；新会话工具名前缀 `mcp__gas-drainage__*`。

前置/配置：
- 本机 Python 3.9+（`gas_mcp.py` 只用标准库）；DSH 环境里若找不到 `python`，设置环境变量
  `GAS_DRAINAGE_PYTHON=D:/anaconda/envs/tes/python.exe` 后重启 DSH，或安装后在 DSH 插件配置把
  `command` 改成 python.exe 绝对路径；
- 本机业务后端需运行在 `GAS_API_BASE`（默认 `http://127.0.0.1:8000`）；
- 仍是只读/dry-run 工具，无写阀工具。

## 快速开始（直接作为 MCP Server / Claude Code / Claude Desktop / Cursor 使用）

```bash
git clone https://github.com/EXYANG520/gas-drainage-mcp.git
cd gas-drainage-mcp
python gas_mcp.py --base-url http://127.0.0.1:8000
```

stdin 输入一行 JSON-RPC 即可测试（见 `tests/test_mcp_smoke.py`）：

```bash
python tests/test_mcp_smoke.py
```

## 在 AI 客户端里配置

### Claude Desktop（Windows）

编辑 `%APPDATA%\Claude\claude_desktop_config.json`：

```json
{
  "mcpServers": {
    "gas-drainage": {
      "command": "D:/anaconda/envs/tes/python.exe",
      "args": ["D:/path/to/gas-drainage-mcp/gas_mcp.py"],
      "env": { "GAS_API_BASE": "http://127.0.0.1:8000" }
    }
  }
}
```

（macOS 路径：`~/Library/Application Support/Claude/claude_desktop_config.json`；把 `command`/`args`
换成本机 Python 与脚本绝对路径。）重启 Claude Desktop 后生效。

### Claude Code

命令行添加：

```bash
claude mcp add gas-drainage -- D:/anaconda/envs/tes/python.exe D:/path/to/gas-drainage-mcp/gas_mcp.py
```

或在项目根建 `.mcp.json`（示例见 `client_configs/claude_code_mcp.example.json`）。

### Cursor / Cline / Continue 等

在对应的 MCP 配置文件（如 Cursor `~/.cursor/mcp.json`、Cline `cline_mcp_settings.json`）加同样的
`mcpServers` 条目即可，格式同上。示例见 `client_configs/`。

## 提供的 MCP Tools（全部只读 / dry-run）

| 工具 | 说明 | 主要参数 |
|---|---|---|
| `check_stack` | 体检：后端在线/硬件模式/N 孔/当前激活档案/可选裂隙场/储层状态 eta 亏空/当前开度/最新监测新鲜度 | `base_url?` |
| `diagnose_live` | 实时诊断（`/api/diagnosis/live`）：逐孔浓度/流量/健康状态/判定线/基线/总管实测 Q/C/`derived`/`extrap` | `seed?, threshold?=0.18, drop_ratio?=0.10` |
| `get_region` | 读大圈：流量/浓度范围、阀门窗口、储层状态缩放 `eta/state_f_q/state_f_c`、拱形启动段外推标记（默认精简，`detail=true` 返回完整 levels/cloud） | `seed?, use_state?=true, detail?=false` |
| `recommend_openings` | 寻优建议（dry-run，不下发）：`feasible`/`valve_ok`/`best_openings`(0~1)/`best_pressure`/`best_conc`/`best_flow`/最近可行点/守住流量组 | `target_conc_percent, target_flow, seed?, use_state?` |
| `plan_openings` | 阀门下发**计划**（`/api/control/plan`，dry-run：夹取/限速/换算 mA/raw），不写入 | `openings: [N]` |
| `get_monitor_rows` | 最近实时监测总管行（`total_q/total_c`，倒序） | `limit?=20` |
| `get_reservoir_state` | 后端储层状态（Langmuir 两态）：`eta/depletion/p_res_mpa/S_ads/model_hours` | — |
| `list_profiles` | 场景档案列表/当前激活档案/默认与现场标定场 | — |

### 安全说明（重要）

- 本 server **没有**暴露 `/api/control/apply`（写阀）：真实开度下发必须由人在系统「智能调控」页
  点「真写阀门」或在受控脚本（如仓库根 `demo_compare.py` / `demo_fault.py`）里经用户确认执行。
- `recommend_openings` 只是建议；`plan_openings` 只是计划；两者都不会改变模拟器/阀门。
- 若需要 AI 写阀能力，请自行在可信环境扩展并加审批/确认令牌/限速/审计，不要直接公开暴露写接口。

### 口径提醒

- `derived=true` 时逐孔 Q/C 是**推算值**（仅总管 Q/C 与阀位为实测）。
- 大圈横轴=总管流量(m³/min)、纵轴=总管浓度(%)；标定段从 `levels_q[0]` 起；低流量「拱形启动段」
  从全关 `(0,0)` 到标定左端点是**外推展示**（`arch_extrapolated=true`），不参与寻优/可行性。
- 本系统的标定面/数据来自 FD 前向模型/仿真/现场构造标定面，写报告时请注明**仿真/标定面口径，非矿上实测**。
- 数字孪生物性参数（孔隙率/`rho_c,V_L,P_L`/`dz`/`P0`/渗透率场）目前为占位/默认值。

## 放到 GitHub 上要注意什么

1. **GitHub 只托管代码，不运行 MCP Server**。别人 `git clone` 后在**自己的、连着后端的机器**上运行
   `gas_mcp.py`（MCP stdio 是本地子进程）。如果想让云端 AI 客户端用，需要把 MCP server 以 HTTP/SSE
   方式部署到可访问后端的云主机/内网穿透，并加鉴权；本项目当前提供的是 stdio 版。
2. **不要提交敏感/大文件**：`backend/data/sensor_data.db`、`profiles/`、训练集/模型、MATLAB 数据、
   缓存等不要放进这个仓库；本仓库只有 MCP 包装代码与文档。`.gitignore` 已忽略常见项。
3. 建议单独建一个公开仓库 `gas-drainage-mcp`，或作为主项目仓库的子目录；发布前确认没有内网 IP/密钥。
4. 别人装好后仍需**启动你自己的业务后端**；MCP Server 只是“AI 客户端 ↔ 后端 API”的桥。
5. 首次发布：

```bash
cd gas-drainage-mcp
git init
git add .
git commit -m "feat: gas-drainage MCP server (read-only/dry-run tools)"
git branch -M main
git remote add origin https://github.com/<your-name>/gas-drainage-mcp.git
git push -u origin main
```

## 目录结构

```
gas-drainage-mcp/
├── gas_mcp.py                  # MCP stdio server（stdlib only）
├── package.json                # DSH bundle 插件清单（dsh.bundle.patch → cordis.patch.yml）
├── cordis.patch.yml            # DSH patch：挂载 dsh-mcp-client + dsh-skill-filesystem
├── lib/index.js                # 最小 DSH carrier 入口
├── skills/gas-drainage/
│   └── SKILL.md                # DSH bundled skill（MCP 工具使用说明）
├── requirements.txt            # 仅标准库（空依赖说明）
├── README.md
├── .gitignore
├── client_configs/             # 各客户端 MCP 配置示例
│   ├── claude_desktop_config.example.json
│   ├── claude_code_mcp.example.json
│   └── cursor_mcp.example.json
└── tests/
    └── test_mcp_smoke.py       # 协议握手/tools 列表 冒烟测试（不依赖后端）
```

## 故障排查

- `请求后端失败 ... Connection refused`：后端没起或地址不对；先启动后端并 `curl http://127.0.0.1:8000/api/health`；
  或设 `GAS_API_BASE`/`--base-url`。
- 客户端看不到工具：确认 JSON 配置路径/命令为**绝对路径**、重启客户端；调试可设 `GAS_MCP_DEBUG=1` 看 stderr 日志。
- stdio 模式**不要**把日志打到 stdout（会破坏 JSON-RPC）；本 server 的调试日志只走 stderr。
