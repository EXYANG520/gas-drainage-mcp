# -*- coding: utf-8 -*-
"""MCP stdio 协议冒烟测试（不依赖后端）：initialize → tools/list → tools/call(连不上后端应 isError)。"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(os.path.dirname(HERE), "gas_mcp.py")


def read_msg(p):
    line = p.stdout.readline()
    if not line:
        raise RuntimeError("server closed stdout")
    return json.loads(line)


def main():
    env = {**os.environ, "GAS_API_BASE": "http://127.0.0.1:59999"}  # 故意不可达
    p = subprocess.Popen([sys.executable, SERVER], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", env=env)
    def send(obj):
        p.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        p.stdin.flush()

    send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
          "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                     "clientInfo": {"name": "smoke", "version": "0.1"}}})
    r = read_msg(p)
    assert r["id"] == 1 and "result" in r, r
    assert r["result"]["serverInfo"]["name"] == "gas-drainage-mcp", r
    send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    r = read_msg(p)
    names = {t["name"] for t in r["result"]["tools"]}
    for must in ("check_stack", "diagnose_live", "get_region",
                 "recommend_openings", "plan_openings", "get_monitor_rows",
                 "get_reservoir_state", "list_profiles"):
        assert must in names, f"missing tool {must}"
    assert "apply_openings" not in names, "写阀工具不应存在"

    send({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
          "params": {"name": "get_reservoir_state", "arguments": {}}})
    r = read_msg(p)
    assert r["result"]["isError"] is True, r

    send({"jsonrpc": "2.0", "id": 4, "method": "ping"})
    r = read_msg(p)
    assert r["id"] == 4 and r.get("result") == {}, r

    p.stdin.close()
    p.wait(timeout=5)
    print("MCP smoke test OK; tools:", sorted(names))


if __name__ == "__main__":
    main()
