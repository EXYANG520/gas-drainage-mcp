#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gas-drainage-mcp —— 钻孔群瓦斯抽采系统 MCP Server（stdio，零第三方依赖）

把「钻孔群瓦斯抽采动态监测-数字孪生-智能诊断调控」后端（默认 http://127.0.0.1:8000）
的只读 / dry-run 接口暴露成 MCP tools，供 Claude Desktop / Claude Code / Cursor / Cline /
Continue 等支持 MCP 的 AI 客户端调用。

设计约束：
  · 仅 Python 标准库（Python 3.9+），无需 pip install；
  · stdio 传输：stdout 只输出 JSON-RPC 协议行，日志一律走 stderr；
  · 默认【只读 / dry-run】，不暴露 /api/control/apply（写阀仍由人在页面/受控脚本确认）；
  · 配置：环境变量 GAS_API_BASE（默认 http://127.0.0.1:8000）；
          --base-url 命令行参数可覆盖；GAS_MCP_DEBUG=1 打印调试到 stderr。

协议：MCP stdio（JSON-RPC 2.0，一行一条 JSON），实现 initialize / ping /
      tools/list / tools/call / resources/list / prompts/list。
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

SERVER_NAME = "gas-drainage-mcp"
SERVER_VERSION = "0.1.0"
DEFAULT_BASE = os.environ.get("GAS_API_BASE", "http://127.0.0.1:8000")
DEBUG = os.environ.get("GAS_MCP_DEBUG", "0") == "1"

# MCP stdio 必须 UTF-8（Windows 默认 GBK 会破坏 JSON-RPC 中文/字符）
for _s in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass


def log(*a):
    if DEBUG:
        print("[gas-drainage-mcp]", *a, file=sys.stderr, flush=True)


class ApiError(RuntimeError):
    pass


def http(method, path, params=None, payload=None, base_url=None, timeout=120):
    base = (base_url or BASE_URL).rstrip("/")
    url = base + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    data = None
    headers = {"Accept": "application/json", "User-Agent": f"{SERVER_NAME}/{SERVER_VERSION}"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise ApiError(f"HTTP {e.code} {method} {path}: {body[:600]}")
    except Exception as e:  # noqa: BLE001
        raise ApiError(f"请求后端失败 {method} {path}: {e}（后端是否已启动？{base}）")


def num_or_none(v):
    try:
        return float(v)
    except Exception:  # noqa: BLE001
        return None


def list_profiles(url=None):
    try:
        prof = http("GET", "/api/scene/profiles", base_url=url)
    except Exception as e:  # noqa: BLE001
        prof = {"_error": str(e)}
    try:
        fields = http("GET", "/api/sensitivity/fields", base_url=url)
    except Exception as e:  # noqa: BLE001
        fields = {"_error": str(e)}
    return {"profiles": prof, "fields": fields}


# --------------------------------------------------------------------- tools
def tool_check_stack(args):
    base = args.get("base_url") or BASE_URL
    out = {"base_url": base, "backend_online": False}
    try:
        http("GET", "/api/health", base_url=base, timeout=8)
        out["backend_online"] = True
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)
        return out
    for key, path in (("control_state", "/api/control/state"),
                      ("hardware", "/api/hardware/status"),
                      ("profiles", "/api/scene/profiles"),
                      ("reservoir", "/api/reservoir/state"),
                      ("fields", "/api/sensitivity/fields")):
        try:
            out[key] = http("GET", path, base_url=base, timeout=10)
        except Exception as e:  # noqa: BLE001
            out[key] = {"_error": str(e)}
    try:
        mon = http("GET", "/api/monitor/table", {"limit": 1, "offset": 0},
                   base_url=base, timeout=10)
        lm = (mon.get("rows") or [None])[0] if isinstance(mon, dict) else None
        out["latest_monitor"] = lm
        if lm and lm.get("timestamp"):
            try:
                t = datetime.fromisoformat(str(lm["timestamp"]))
                out["latest_age_s"] = round((datetime.now() - t).total_seconds(), 1)
            except Exception:  # noqa: BLE001
                out["latest_age_s"] = None
    except Exception as e:  # noqa: BLE001
        out["latest_monitor"] = {"_error": str(e)}
    hw = out.get("hardware") or {}
    cs = out.get("control_state") or {}
    rf = out.get("reservoir") or {}
    prof = out.get("profiles") or {}
    fields = out.get("fields") or {}
    out["summary"] = {
        "mode": hw.get("mode"), "n_drills": hw.get("n_drills"),
        "write_enabled": hw.get("write_enabled"),
        "active_profile_seed": prof.get("active"),
        "default_field": fields.get("default"), "onsite_field": fields.get("onsite"),
        "current_openings": cs.get("current_openings"),
        "reservoir_eta": rf.get("eta"), "reservoir_depletion": rf.get("depletion"),
        "reservoir_model_hours": rf.get("model_hours"),
    }
    return out


def tool_diagnose_live(args):
    seed = args.get("seed")
    payload = {
        "threshold": float(args.get("threshold", 0.18)),
        "drop_ratio": float(args.get("drop_ratio", 0.10)),
    }
    if seed is not None:
        payload["seed"] = int(seed)
    res = http("POST", "/api/diagnosis/live", payload=payload)
    out = dict(res)
    out.setdefault("_note", "derived=true 时逐孔 Q/C 为推算值（仅总管 Q/C 与阀位为实测）")
    return out


def _compact_region(reg, detail=False):
    if detail:
        return reg
    lq = reg.get("levels_q") or []
    lo = reg.get("levels_c_min") or []
    hi = reg.get("levels_c_max") or []
    out = {
        "seed": reg.get("seed"), "num_levels": reg.get("num_levels"),
        "n_holes": len(reg.get("p_min") or []),
        "q_range_m3_min": [lq[0], lq[-1]] if lq else None,
        "q_max": reg.get("q_max"),
        "conc_range": [min(lo), max(hi)] if lo and hi else None,
        "valve_q_window": [reg.get("valve_q_lo"), reg.get("valve_q_hi")],
        "total_only": reg.get("total_only"), "space": reg.get("space"),
        "state_applied": reg.get("state_applied"),
        "state_eta": reg.get("state_eta"),
        "state_depletion": reg.get("state_depletion"),
        "state_f_q": reg.get("state_f_q"), "state_f_c": reg.get("state_f_c"),
        "state_model_hours": reg.get("state_model_hours"),
        "arch_extrapolated": reg.get("arch_extrapolated"),
        "_note": "大圈横轴=流量/纵轴=浓度%；标定段为 levels_q[0]~q_max；"
                 "拱形启动段(全关0,0→标定左端)是外推展示，不参与寻优可行性；"
                 "state_applied=true 时流量/浓度已乘储层 eta",
    }
    return out


def tool_get_region(args):
    seed = args.get("seed")
    use_state = bool(args.get("use_state", True))
    reg = http("GET", "/api/optimize/region",
               {"seed": seed, "use_state": 1 if use_state else 0})
    return _compact_region(reg, bool(args.get("detail", False)))


def tool_recommend_openings(args):
    if args.get("target_conc_percent") is None or args.get("target_flow") is None:
        raise ApiError("需要 target_conc_percent（%）与 target_flow（m³/min）")
    seed = args.get("seed")
    use_state = bool(args.get("use_state", True))
    payload = {
        "target_conc_percent": float(args["target_conc_percent"]),
        "target_flow": float(args["target_flow"]),
        "use_state": use_state,
    }
    if seed is not None:
        payload["seed"] = int(seed)
    res = http("POST", "/api/optimize", payload=payload)
    out = dict(res)
    out["_note"] = ("仅寻优建议（dry-run），未下发阀门；真正写阀需用户确认后在页面「真写阀门」"
                    "或显式调用 /api/control/apply(confirm=true)。feasible=大圈数学可达；"
                    "valve_ok=真实阀门窗口可达。")
    return out


def tool_plan_openings(args):
    ops = args.get("openings")
    if not isinstance(ops, list) or not ops:
        raise ApiError("openings 必须是开度数组（0~1）")
    res = http("POST", "/api/control/plan", payload={"openings": [float(x) for x in ops]})
    out = dict(res)
    out["_note"] = "仅生成下发计划（dry-run），未写入阀门"
    return out


def tool_get_monitor_rows(args):
    limit = max(1, min(int(args.get("limit", 20)), 200))
    res = http("GET", "/api/monitor/table", {"limit": limit, "offset": 0})
    rows = res.get("rows") or []
    return {"total": res.get("total"), "limit": limit, "rows": rows,
            "_note": "rows 按时间倒序（最新在前）；total_q 单位 m³/min，total_c 为 0~1 小数"}


def tool_get_reservoir_state(args):
    return http("GET", "/api/reservoir/state")


def tool_list_profiles(args):
    res = list_profiles()
    return res


TOOLS = [
    {
        "name": "check_stack",
        "description": "体检：检查瓦斯抽采系统后端/模拟器状态、硬件模式、N 孔、当前激活档案、"
                       "可选裂隙场、储层状态 eta/亏空、当前开度、最新监测数据新鲜度。",
        "inputSchema": {
            "type": "object", "properties": {
                "base_url": {"type": "string", "description": "可选：后端地址，默认 GAS_API_BASE/127.0.0.1:8000"}
            }, "additionalProperties": False,
        },
    },
    {
        "name": "diagnose_live",
        "description": "实时诊断：用最新实时样本调 /api/diagnosis/live，返回逐孔浓度/流量/健康状态"
                       "（健康/注意/不健康）、判定线、基线、总管实测 Q/C、derived/extrap 标记。只读。",
        "inputSchema": {
            "type": "object", "properties": {
                "seed": {"type": "integer", "description": "裂隙场/档案种子；省略=默认"},
                "threshold": {"type": "number", "description": "绝对浓度及格线（默认 0.18）"},
                "drop_ratio": {"type": "number", "description": "允许相对基线下滑比例（默认 0.10）"},
            }, "additionalProperties": False,
        },
    },
    {
        "name": "get_region",
        "description": "读大圈（可达域）：横轴流量/纵轴浓度的可达浓度区间、标定流量范围、阀门可达窗口、"
                       "储层状态 eta 与缩放系数、拱形启动段外推标记。只读。",
        "inputSchema": {
            "type": "object", "properties": {
                "seed": {"type": "integer"},
                "use_state": {"type": "boolean", "description": "是否按储层状态缩放（默认 true）"},
                "detail": {"type": "boolean", "description": "true 返回完整 levels/cloud 数组（默认 false 精简）"},
            }, "additionalProperties": False,
        },
    },
    {
        "name": "recommend_openings",
        "description": "寻优建议（dry-run，不下发）：给定目标浓度(%)与目标流量(m³/min)，返回是否可行"
                       "（feasible）、阀门窗口是否可达（valve_ok）、推荐逐孔开度(0~1)/压力、最优点 C/Q、"
                       "最近可行点等。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_conc_percent": {"type": "number", "description": "目标总管浓度 %"},
                "target_flow": {"type": "number", "description": "目标总管流量 m³/min"},
                "seed": {"type": "integer"},
                "use_state": {"type": "boolean", "description": "是否按储层状态缩放（默认 true）"},
            }, "required": ["target_conc_percent", "target_flow"], "additionalProperties": False,
        },
    },
    {
        "name": "plan_openings",
        "description": "阀门下发计划（仅 dry-run：夹取/限速/换算 mA/raw 与回显），不写入阀门。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "openings": {"type": "array", "items": {"type": "number"},
                             "description": "逐孔开度数组 0~1，长度=当前孔数 N"},
            }, "required": ["openings"], "additionalProperties": False,
        },
    },
    {
        "name": "get_monitor_rows",
        "description": "取最近实时监测总管数据（sensor_data 的 total_q/total_c，按时间倒序）。只读。",
        "inputSchema": {
            "type": "object", "properties": {
                "limit": {"type": "integer", "description": "返回条数 1~200（默认 20）"}
            }, "additionalProperties": False,
        },
    },
    {
        "name": "get_reservoir_state",
        "description": "读后端储层状态（Langmuir 两态模型）：eta、亏空 depletion、p_res、S_ads、模型时间。只读。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_profiles",
        "description": "列出场景档案与可选裂隙场（含当前激活档案、默认/现场标定场）。只读。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]

TOOL_FUNCS = {
    "check_stack": tool_check_stack,
    "diagnose_live": tool_diagnose_live,
    "get_region": tool_get_region,
    "recommend_openings": tool_recommend_openings,
    "plan_openings": tool_plan_openings,
    "get_monitor_rows": tool_get_monitor_rows,
    "get_reservoir_state": tool_get_reservoir_state,
    "list_profiles": tool_list_profiles,
}


# --------------------------------------------------------------------- JSON-RPC stdio
def _send(obj):
    line = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def _resp(id_, result):
    _send({"jsonrpc": "2.0", "id": id_, "result": result})


def _err(id_, code, message):
    _send({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}})


def handle_message(msg):
    if not isinstance(msg, dict):
        return _err(None, -32600, "Invalid Request")
    method = msg.get("method")
    id_ = msg.get("id", None) if "id" in msg else None
    is_notification = "id" not in msg
    params = msg.get("params") or {}
    if method is None:
        if not is_notification:
            return _err(id_, -32600, "Invalid Request")
        return
    try:
        if method == "initialize":
            pv = params.get("protocolVersion") or "2024-11-05"
            result = {
                "protocolVersion": pv if isinstance(pv, str) else "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": ("钻孔群瓦斯抽采系统 MCP Server：只读/dry-run 工具；"
                                 "写阀必须由人在系统页面确认，本 server 不提供写阀工具。"),
            }
            if not is_notification:
                _resp(id_, result)
            return
        if method == "notifications/initialized":
            return
        if method in ("notifications/cancelled", "notifications/roots/list_changed"):
            return
        if method == "ping":
            if not is_notification:
                _resp(id_, {})
            return
        if method == "tools/list":
            if not is_notification:
                _resp(id_, {"tools": TOOLS})
            return
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            if name not in TOOL_FUNCS:
                if not is_notification:
                    _resp(id_, {"content": [{"type": "text", "text": f"未知工具：{name}"}],
                                "isError": True})
                return
            try:
                result = TOOL_FUNCS[name](args)
                text = json.dumps(result, ensure_ascii=False, indent=1, default=str)
                if not is_notification:
                    _resp(id_, {"content": [{"type": "text", "text": text}], "isError": False})
            except Exception as e:  # noqa: BLE001
                log("tool error", name, repr(e))
                if not is_notification:
                    _resp(id_, {"content": [{"type": "text",
                                             "text": f"工具 {name} 执行失败：{e}"}],
                                "isError": True})
            return
        if method == "resources/list":
            if not is_notification:
                _resp(id_, {"resources": []})
            return
        if method == "prompts/list":
            if not is_notification:
                _resp(id_, {"prompts": []})
            return
        if method in ("resources/templates/list", "logging/setLevel"):
            if not is_notification:
                _resp(id_, {})
            return
        if not is_notification:
            _err(id_, -32601, f"Method not found: {method}")
    except Exception as e:  # noqa: BLE001
        log("handle error", repr(e))
        if not is_notification:
            _err(id_, -32603, f"Internal error: {e}")


def main():
    global BASE_URL
    ap = argparse.ArgumentParser(description="gas-drainage MCP server (stdio, stdlib only)")
    ap.add_argument("--base-url", default=DEFAULT_BASE,
                    help="后端地址（默认环境变量 GAS_API_BASE 或 http://127.0.0.1:8000）")
    ap.add_argument("--version", action="version", version=SERVER_VERSION)
    args = ap.parse_args()
    BASE_URL = str(args.base_url).rstrip("/")
    log("started; base_url=", BASE_URL)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as e:  # noqa: BLE001
            _err(None, -32700, f"Parse error: {e}")
            continue
        if isinstance(msg, list):        # 兼容批处理（JSON-RPC batch）
            for m in msg:
                handle_message(m)
        else:
            handle_message(msg)


if __name__ == "__main__":
    BASE_URL = DEFAULT_BASE
    main()
