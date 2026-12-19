/**
 * gas-drainage-mcp — DeepSeek Harness (DSH) bundle carrier entry.
 *
 * 实际工具/技能由 cordis.patch.yml 挂载的 DSH 内置插件提供：
 *   - @deepseek-ai/dsh-mcp-client       启动 gas_mcp.py（stdio MCP，工具前缀 mcp__gas-drainage__）
 *   - @deepseek-ai/dsh-skill-filesystem 引入本包 skills/gas-drainage/SKILL.md
 *
 * 本入口保持最小：导出插件名与包目录解析辅助，便于调试。
 */
import { createRequire } from 'node:module'
import { dirname, join } from 'node:path'

export const name = 'gas-drainage-mcp'
export const PACKAGE_NAME = 'gas-drainage-mcp'
export const inject = []

/** 解析本包安装目录（基于 DSH profile 的 baseUrl）。 */
export function resolvePackageDir(profileBaseUrl) {
  if (!profileBaseUrl) {
    throw new Error('gas-drainage-mcp: missing DSH profile baseUrl')
  }
  const manifest = createRequire(profileBaseUrl).resolve(`${PACKAGE_NAME}/package.json`)
  return dirname(manifest)
}

/** 供调试：脚本/技能目录绝对路径。 */
export function resolvePaths(profileBaseUrl) {
  const dir = resolvePackageDir(profileBaseUrl)
  return { dir, mcpServer: join(dir, 'gas_mcp.py'), skills: join(dir, 'skills') }
}

export function apply() {
  // 工具注册由 cordis.patch.yml 中的两个内置插件完成，这里无需额外动作。
}
