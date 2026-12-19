---
name: gas-drainage
description: 钻孔群瓦斯抽采数字孪生/智能诊断调控（D:\Desktop\代码）的 DeepSeek Harness 技能。用户提到瓦斯抽采、钻孔群、数字孪生、实时诊断、健康度、大圈/小圈、寻优/开度、供气 A/B 对比、异常定位、PLC 模拟器、场景档案、储层状态时使用；通过 mcp__gas-drainage__* 工具完成只读诊断与 dry-run 寻优建议，不越权写阀。
---

# 钻孔群瓦斯抽采 · DeepSeek Harness 技能

本技能配合本插件挂载的 MCP 工具 `mcp__gas-drainage__*` 使用（工具由 `gas_mcp.py` 提供，
默认连接后端 `http://127.0.0.1:8000`，可用环境变量 `GAS_API_BASE` 修改）。

**原则：先查状态，再动；只读/建议优先；写阀必须用户确认；不编造数值；结论带口径。**

## 工具清单（全部只读 / dry-run）

| 工具 | 用途 |
|---|---|
| `mcp__gas-drainage__check_stack` | 体检：后端在线、硬件模式(sim/rtu)、N 孔、当前激活档案、可选裂隙场、储层状态 eta/亏空、当前开度、最新监测新鲜度 |
| `mcp__gas-drainage__diagnose_live` | 实时诊断（`/api/diagnosis/live`）：逐孔浓度/流量/健康状态（健康/注意/不健康）、判定线、基线、总管实测 Q/C、derived/extrap |
| `mcp__gas-drainage__get_region` | 读大圈：横轴流量、纵轴浓度；标定流量范围、阀门可达窗口、储层状态 eta 与 f_q/f_c、拱形启动段外推标记（默认精简；`detail=true` 返回 levels/cloud） |
| `mcp__gas-drainage__recommend_openings` | 寻优建议（dry-run，不下发）：目标浓度(%)/流量(m³/min) → feasible/valve_ok/best_openings(0~1)/best_pressure/best_conc/best_flow/最近可行点/守住流量组 |
| `mcp__gas-drainage__plan_openings` | 阀门下发计划（`/api/control/plan`，dry-run：夹取/限速/换算 mA/raw），不写入 |
| `mcp__gas-drainage__get_monitor_rows` | 最近实时监测总管行（total_q/total_c，时间倒序） |
| `mcp__gas-drainage__get_reservoir_state` | 后端储层状态（Langmuir 两态）：eta、亏空、p_res_mpa、S_ads、model_hours |
| `mcp__gas-drainage__list_profiles` | 场景档案与可选裂隙场（含激活档案、默认/现场标定场） |

## 标准流程

1. **体检 / “系统什么状态”**：调用 `mcp__gas-drainage__check_stack`。若 `backend_online=false`，
   告知用户按顺序启动：`plc_simulator.py <种子>` → `backend/run.py` → `frontend npm run dev`；
   不要擅自留后台进程。
2. **实时诊断 / “哪孔不健康”**：调用 `mcp__gas-drainage__diagnose_live`（可传 seed/threshold/drop_ratio），
   总结逐孔状态、最差孔、总管实测 Q/C；`derived=true` 时说明逐孔 Q/C 为推算值。
3. **大圈 + 寻优建议**：先 `get_region` 看流量范围/阀门窗口/状态缩放，再 `recommend_openings`
   （目标填浓度%与流量 m³/min）。汇报 feasible（大圈数学可达）、valve_ok（真实阀门窗口）、
   推荐开度（%）、对应压力；**只给建议，禁止自动写阀**。
4. **供气 A/B 对比、异常注入**：本 MCP 不暴露写阀；如需演示请由用户在项目目录运行
   `D:/Desktop/代码/demo_compare.py` 或 `demo_fault.py`（会真写模拟器，需用户确认）。
5. **数据查询**：`get_monitor_rows`、`get_reservoir_state`、`list_profiles`。

## 安全与口径红线

- **写阀红线**：本插件不含 `/api/control/apply`；任何真写阀门必须用户确认后在页面/受控脚本执行；
  `recommend_openings`/`plan_openings` 都只是建议或计划。
- **数据口径**：仿真/标定面数据不是矿上实测；`derived=true` 逐孔为推算值；
  大圈拱形启动段（全关 `(0,0)` → 标定左端点）是外推展示，不参与寻优可行性；
  数字孪生物性参数目前为占位/默认值，不能说与真实矿场一致。
- **文件红线**：不动 `matlab` 下 FD 原件/61 场数据/反演缓存；不删用户档案/数据库。
- **回答格式**：先给结论，再给关键数值/工具来源，最后标注口径。
