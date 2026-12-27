// SPDX-License-Identifier: Apache-2.0
// Writes the library's interfaces and MIR with the compiler as a module, under Node, into OUT/lib.
// Experimental, not verified.
//
//   node --stack-size=60000 library.mjs COMPILER.wasm OUT
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { tool } from './tool.mjs';
import { LIBRARY, words } from './compile.mjs';

const [compilerPath, out] = process.argv.slice(2);
const tree = fileURLToPath(new URL('../../../library', import.meta.url));
const compiler = new WebAssembly.Module(readFileSync(compilerPath));
const files = {};
const take = (folder, as) => {
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    const path = join(folder, entry.name);
    if (entry.isDirectory()) take(path, `${as}/${entry.name}`);
    else files[`${as}/${entry.name}`] = readFileSync(path);
  }
};
for (const [name] of LIBRARY) take(join(tree, name, 'src'), `library/${name}/src`);
files["lib/.keep"] = new Uint8Array(0);

mkdirSync(join(out, 'lib'), { recursive: true });
for (const [name, dependencies] of LIBRARY) {
  for (const step of ['interface', 'mir']) {
    const start = performance.now();
    const result = tool(compiler, { args: ['rattle', ...words(step, name, dependencies, `library/${name}/src/lib.rt`)], files });
    const seconds = ((performance.now() - start) / 1000).toFixed(2);
    console.log(`${name} ${step}: status ${result.status}, ${seconds} s, ${result.memoryBytes} bytes of memory`);
    if (result.status !== 0) {
      console.log(result.stderr.slice(0, 3000), result.reason, result.stack?.slice(0, 1500) ?? '');
      process.exit(1);
    }
    for (const extension of step === 'interface' ? ['rti', 'rtc'] : ['mir']) {
      const path = `lib/${name}.${extension}`;
      const bytes = result.files.get(path);
      files[path] = bytes;
      writeFileSync(join(out, path), bytes);
    }
  }
}
