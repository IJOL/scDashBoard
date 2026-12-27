// Preload for deepseek-harness on this machine (node --require).
// esbuild hands sources over 1 MiB to its service through %TEMP%\esbuild-<hash>
// and fails here when it deletes that file ("Acceso denegado"). When the write
// fails, esbuild sends the source inline instead, so refuse only that write.
// tsx's synchronous transforms run in a worker that esbuild starts with an
// empty execArgv, so this file is also preloaded into that worker.
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const threads = require('node:worker_threads')

const writeFile = fs.writeFile
fs.writeFile = function (file, ...rest) {
  const callback = rest[rest.length - 1]
  if (typeof file === 'string' && typeof callback === 'function'
    && path.dirname(path.resolve(file)) === path.resolve(os.tmpdir())
    && /^esbuild-[0-9a-f]{64}$/.test(path.basename(file))) {
    process.nextTick(callback, new Error('esbuild temp file skipped'))
    return
  }
  return writeFile.call(this, file, ...rest)
}

const { Worker } = threads
threads.Worker = class extends Worker {
  constructor(file, options) {
    const isEsbuild = typeof file === 'string' && /[\\/]esbuild[\\/]lib[\\/]main\.js$/.test(file)
    super(file, isEsbuild
      ? { ...options, execArgv: [...(options?.execArgv ?? []), '--require', __filename] }
      : options)
  }
}
