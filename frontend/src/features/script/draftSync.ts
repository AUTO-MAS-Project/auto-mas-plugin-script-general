import type { PluginPanelChange, PluginPanelConfig } from '@auto-mas/host'

// 宿主从写队列逐次回读，面板可能已在编辑下一项。每个字段只认最后一次提交，
// 包括用户快速切换回同一值的情况。失焦前的修改留给离开页面时的检查点。
export function createDraftSync(local: PluginPanelConfig, normalize: (write: () => void) => void) {
  const last: PluginPanelConfig = {}
  const pending = new Map<string, PluginPanelChange>()

  function begin(changes: PluginPanelChange[]) {
    for (const change of changes) {
      const { group, field, value } = change
      local[group][field] = value
      pending.set(group + '.' + field, change)
    }
  }

  function finish(changes: PluginPanelChange[]) {
    for (const change of changes) {
      const id = change.group + '.' + change.field
      if (pending.get(id) === change) pending.delete(id)
    }
  }

  function read(remote: PluginPanelConfig, saved?: PluginPanelChange[]) {
    for (const [group, fields] of Object.entries(local)) {
      const incoming = remote[group]
      if (!incoming) continue
      const previous = (last[group] ??= {})
      for (const field of Object.keys(fields)) {
        if (!Object.hasOwn(incoming, field)) continue
        const request = pending.get(group + '.' + field)
        const write = () => {
          fields[field] = incoming[field]
        }
        if (request) {
          if (saved?.includes(request) && fields[field] === request.value) normalize(write)
        } else if (!Object.hasOwn(previous, field) || fields[field] === previous[field]) {
          write()
        }
        previous[field] = incoming[field]
      }
    }
  }

  function unsaved() {
    const changes: PluginPanelChange[] = []
    for (const [group, fields] of Object.entries(last)) {
      for (const [field, previous] of Object.entries(fields)) {
        const value = local[group][field]
        if (value !== previous && pending.get(group + '.' + field)?.value !== value) {
          changes.push({ group, field, value })
        }
      }
    }
    return changes
  }

  return { begin, finish, read, unsaved, last }
}
