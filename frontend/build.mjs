import { resolve } from 'node:path'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import MarkdownIt from 'markdown-it'
import vue from '@vitejs/plugin-vue'
import { build } from 'vite'

const outDir = resolve(import.meta.dirname, '../src/auto_mas_general_adapter/ui')

// 清理旧的 HTML 与 assets 产物
for (const legacy of ['script.html', 'user.html', 'plan.html', 'assets']) {
  rmSync(resolve(outDir, legacy), { recursive: true, force: true })
}

// 单文件面板不携带 Markdown 解析器。每个主题和目录由同一次解析生成。
mkdirSync(outDir, { recursive: true })
const md = new MarkdownIt({ html: true, linkify: true, typographer: true })
md.renderer.rules.heading_open = (tokens, index, options, env, self) => {
  const token = tokens[index]
  const title = tokens[index + 1].content.trim()
  const level = Number(token.tag.slice(1))
  const id = title
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s-]/gu, '')
    .replace(/\s+/g, '-')
  token.attrSet('id', id)
  if (level === 2 || level === 3) env.toc.push({ level, title, id })
  return self.renderToken(tokens, index, options)
}

for (const key of ['split', 'regex', 'expression', 'multiline']) {
  const source = resolve(import.meta.dirname, 'src/features/script/docs/' + key + '-doc.md')
  const toc = []
  const html = md.render(readFileSync(source, 'utf8'), { toc })
  writeFileSync(resolve(outDir, 'help-' + key + '.json'), JSON.stringify({ html, toc }) + '\n')
}

const globals = {
  vue: '__AUTO_MAS_HOST__.vue',
  'ant-design-vue': '__AUTO_MAS_HOST__.antd',
  '@ant-design/icons-vue': '__AUTO_MAS_HOST__.icons',
  '@auto-mas/controls': '__AUTO_MAS_HOST__.controls',
  '@auto-mas/host': '__AUTO_MAS_HOST__.host',
  '@auto-mas/ui': '__AUTO_MAS_HOST__.ui',
  '@auto-mas/blocks': '__AUTO_MAS_HOST__.blocks',
  'vue-i18n': '__AUTO_MAS_HOST__.vueI18n',
  vuedraggable: '__AUTO_MAS_HOST__.vuedraggable',
  dayjs: '__AUTO_MAS_HOST__.dayjs',
}
const external = Object.keys(globals)

const entries = [
  { name: 'script', entry: resolve(import.meta.dirname, 'src/entries/script.ts') },
  { name: 'user', entry: resolve(import.meta.dirname, 'src/entries/user.ts') },
  { name: 'plan', entry: resolve(import.meta.dirname, 'src/entries/plan.ts') },
]

for (const { name, entry } of entries) {
  await build({
    configFile: false,
    root: import.meta.dirname,
    publicDir: false,
    plugins: [vue()],
    define: {
      'process.env.NODE_ENV': JSON.stringify('production'),
    },
    build: {
      outDir,
      emptyOutDir: false,
      assetsInlineLimit: 0,
      cssCodeSplit: false,
      lib: {
        entry,
        name: '__AUTO_MAS_PLUGIN_MODULE__',
        formats: ['iife'],
        fileName: () => `${name}.js`,
      },
      rolldownOptions: {
        external,
        output: {
          exports: 'default',
          globals,
          assetFileNames: assetInfo =>
            assetInfo.names?.some(file => file.endsWith('.css'))
              ? `${name}.css`
              : '[name][extname]',
        },
      },
    },
  })
}
