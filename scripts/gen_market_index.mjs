#!/usr/bin/env node
// 生成插件市场索引（格式 1）：固定当前 HEAD 的提交 SHA，输出 market/plugin-market.json
// 用法：node scripts/gen_market_index.mjs [--commit <sha>]
import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
const repoUrl = 'https://github.com/superluckyduck/dsh-plugin-canvas-workbench'

const argCommit = process.argv.indexOf('--commit')
const commit = argCommit > -1
  ? process.argv[argCommit + 1]
  : execFileSync('git', ['-C', root, 'rev-parse', 'HEAD'], { encoding: 'utf8' }).trim()
if (!/^[0-9a-f]{40}$/.test(commit)) {
  console.error(`提交 SHA 不合法：${commit}（需 40 位小写十六进制）`)
  process.exit(1)
}

const index = {
  format: 1,
  title: { en: 'Canvas Workbench Plugins', zh: '画布工作台插件' },
  description: {
    en: 'Plugins published from superluckyduck/dsh-plugin-canvas-workbench.',
    zh: '由 superluckyduck/dsh-plugin-canvas-workbench 发布的插件。',
  },
  metadata: {
    categories: { creative: { title: { en: 'Creative', zh: '创作' } } },
    labels: {
      image: { title: { en: 'Image generation', zh: '图像生成' } },
      canvas: { title: { en: 'Infinite canvas', zh: '无限画布' } },
    },
  },
  plugins: [
    {
      name: pkg.name,
      title: { en: 'Canvas Workbench', zh: '画布生图工作台' },
      description: {
        en: 'Infinite canvas, guided panel generation, masked local editing and an asset library in one workbench.',
        zh: '无限画布、面板生图、局部编辑、作品与素材四合一，单一 SQLite 存储，上游渠道在界面里配。',
      },
      icon: 'https://raw.githubusercontent.com/superluckyduck/dsh-plugin-canvas-workbench/main/icon.svg',
      author: 'superluckyduck',
      homepage: repoUrl,
      repository: { url: repoUrl },
      metadata: {
        category: 'creative',
        keywords: ['dsh', 'dsh-plugin', 'canvas', 'image-workbench', 'image-generation'],
        labels: ['image', 'canvas'],
      },
      versions: [
        {
          version: pkg.version,
          publishTimestamp: Math.floor(Date.now() / 1000),
          source: { type: 'git', url: repoUrl, commit },
          engines: { dsh: '>=0.2.1-rc.2' },
        },
      ],
    },
  ],
}

const out = join(root, 'market', 'plugin-market.json')
mkdirSync(dirname(out), { recursive: true })
writeFileSync(out, JSON.stringify(index, null, 2) + '\n', 'utf8')
console.log(`已写入 ${out}（${pkg.name}@${pkg.version} @ ${commit.slice(0, 7)}）`)