import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { Plugin } from 'vite'

export const LICENSES_FILE = 'third-party-licenses.txt'

const SEPARATOR = '='.repeat(80)
const LICENSE_FILE = /^(licen[sc]e|copying|notice)/i

interface LockEntry {
  version?: string
  dev?: boolean
  optional?: boolean
  peer?: boolean
}

function readTexts(directory: string): string[] {
  if (!existsSync(directory)) return []
  return readdirSync(directory, { withFileTypes: true })
    .filter(entry => entry.isFile() && LICENSE_FILE.test(entry.name))
    .map(entry => readFileSync(join(directory, entry.name), 'utf8').trim())
}

/** Our own copy for packages that ship no license file: `@scope/name` is `@scope__name.txt`. */
function readExtraText(root: string, name: string): string[] {
  const file = join(root, 'vite-plugins/licenses', `${name.replace('/', '__')}.txt`)
  return existsSync(file) ? [readFileSync(file, 'utf8').trim()] : []
}

function packageSection(root: string, path: string, entry: LockEntry): string {
  const directory = join(root, path)
  const manifest = JSON.parse(readFileSync(join(directory, 'package.json'), 'utf8'))
  const name = path.slice(path.lastIndexOf('node_modules/') + 'node_modules/'.length)
  const license = manifest.license ?? 'see license text'
  const texts = [...readTexts(directory), ...readExtraText(root, name)]
  if (!texts.length) {
    throw new Error(`${name} has no license text; add one in vite-plugins/licenses`)
  }
  return `${SEPARATOR}\n${name} ${entry.version}\nLicense: ${license}\n\n${texts.join('\n\n')}\n`
}

/** License texts of the npm packages in the build and of the fonts in public/assets/fonts. */
export function collectLicenses(root: string): string {
  const lock = JSON.parse(readFileSync(join(root, 'package-lock.json'), 'utf8'))
  const packages = Object.entries(lock.packages as Record<string, LockEntry>)
    .filter(([path, entry]) => path && !entry.dev && !entry.optional && !entry.peer)
    .map(([path, entry]) => packageSection(root, path, entry))

  const fontDirectory = join(root, 'public/assets/fonts/licenses')
  const fonts = readdirSync(fontDirectory)
    .filter(file => /-LICENSE\.(txt|md)$/.test(file))
    .sort()
    .map(file => `${SEPARATOR}\nFont: ${file.replace(/-LICENSE\.\w+$/, '')}\n\n${readFileSync(join(fontDirectory, file), 'utf8').trim()}\n`)

  return ['TaleWeaver contains the following third-party software.\n', 'Web app\n', ...packages, ...fonts].join('\n')
}

/** Writes the license texts next to index.html, as their licenses require for a built app. */
export function thirdPartyLicenses(root: string): Plugin {
  return {
    name: 'third-party-licenses',
    apply: 'build',
    generateBundle() {
      this.emitFile({ type: 'asset', fileName: LICENSES_FILE, source: collectLicenses(root) })
    },
  }
}
