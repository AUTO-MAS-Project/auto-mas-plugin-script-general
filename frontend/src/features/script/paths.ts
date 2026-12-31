// 通用脚本路径处理。外部日志可位于 Roaming 或 Local，移动根目录时不能重写。
export const pathUtils = {
  // 检查路径是否为绝对路径
  isAbsolute(pathStr: string): boolean {
    if (!pathStr || pathStr === '.') return false
    // Windows: C:\ 或 D:\ 等
    // Unix/Linux: /
    return /^[a-zA-Z]:[\\/]/.test(pathStr) || pathStr.startsWith('/')
  },

  // 解析相对路径为绝对路径
  resolvePath(basePath: string, relativePath: string): string {
    if (!basePath || basePath === '.' || !relativePath || relativePath === '.') {
      return relativePath || '.'
    }

    // 如果 relativePath 已经是绝对路径，直接返回
    if (this.isAbsolute(relativePath)) {
      return relativePath
    }

    // 规范化路径分隔符
    const normalizePath = (p: string) => p.replace(/\\/g, '/')
    const posix = basePath.startsWith('/')
    const baseNorm = posix ? basePath : normalizePath(basePath)
    const relativeNorm = posix ? relativePath : normalizePath(relativePath)

    // 分割路径
    const baseParts = baseNorm.split('/').filter(Boolean)
    const relativeParts = relativeNorm.split('/').filter(Boolean)

    // 处理相对路径
    for (const part of relativeParts) {
      if (part === '..') {
        if (
          posix ||
          baseParts.length > 1 ||
          (baseParts.length === 1 && !baseParts[0].includes(':'))
        ) {
          baseParts.pop()
        }
      } else if (part !== '.') {
        baseParts.push(part)
      }
    }

    // 重新组合路径
    if (posix) return '/' + baseParts.join('/')
    let result = baseParts.join('/')

    // 对于 Windows 路径，确保驱动器字母格式正确
    if (result.includes(':')) {
      // 移除多余的斜杠并确保正确格式
      result = result.replace(/\/+/g, '/')
      result = result.replace(/^([a-zA-Z]):\/+/, '$1:/')

      // 如果只有驱动器字母，添加根路径斜杠
      if (/^[a-zA-Z]:$/.test(result)) {
        result += '/'
      }
    } else if (!result.startsWith('/')) {
      // 对于非 Windows 路径，确保以 / 开头
      result = '/' + result
    }

    // 最终规范化处理
    return this.normalizePath(result)
  },

  // 将 Windows 路径转换为标准格式
  normalizePath(pathStr: string): string {
    if (!pathStr || pathStr === '.') return pathStr

    if (/^(?:\\\\|\/\/)/.test(pathStr)) return '//' + pathStr.slice(2).replace(/\\/g, '/')
    if (pathStr.startsWith('/')) return pathStr.replace(/\/+/g, '/').replace(/(.+)\/$/, '$1')

    // 替换反斜杠为正斜杠
    let normalized = pathStr.replace(/\\/g, '/')

    // 移除多余的斜杠，但保留驱动器字母后的单个冒号
    normalized = normalized.replace(/\/+/g, '/')

    // 确保 Windows 驱动器路径格式正确 (例如 C:/path)
    normalized = normalized.replace(/^([a-zA-Z]):\/+/, '$1:/')

    // 移除末尾的斜杠（除非是根目录）
    if (normalized.length > 1 && normalized.endsWith('/')) {
      normalized = normalized.slice(0, -1)
    }

    return normalized
  },
}

// 只记录确属旧脚本根的日志路径。不同盘或 UNC 的绝对路径不是可迁移的相对路径。
export function generalLogPathRelation(root: string, target: string | null) {
  if (!target || target === '.') return ''
  const unc = /^(?:\\\\|\/\/)/
  if (!pathUtils.isAbsolute(target) && !unc.test(target)) return target
  const windows = /^[a-z]:[\\/]/i.test(root) || unc.test(root)
  const normalize = (value: string) => (windows ? value.replace(/\\/g, '/') : value)
  const prefix = normalize(root).replace(/\/+$/, '') + '/'
  const absolute = normalize(target)
  const inside = windows
    ? absolute.toLowerCase().startsWith(prefix.toLowerCase())
    : absolute.startsWith(prefix)
  return inside ? absolute.slice(prefix.length) : ''
}
