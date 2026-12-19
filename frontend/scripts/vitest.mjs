// Start Vitest from the canonical path. From a lowercase drive (c:\, as VS Code opens folders) its
// workers load Vitest as c:\ while test files import it as C:\, so every suite fails with
// "Cannot read properties of undefined (reading 'config')".
import { realpathSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'

const canonical = (url) => realpathSync.native(fileURLToPath(url))

process.chdir(realpathSync.native(process.cwd()))
await import(pathToFileURL(canonical(new URL('../node_modules/vitest/vitest.mjs', import.meta.url))).href)
