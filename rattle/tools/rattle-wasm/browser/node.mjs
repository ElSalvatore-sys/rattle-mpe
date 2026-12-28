// SPDX-License-Identifier: Apache-2.0
// Compiles and runs one program under Node, with the compiler and the generator as modules.
// Experimental, not verified.
//
//   node --stack-size=60000 node.mjs COMPILER.wasm GENERATOR.wasm LIBRARY PROGRAM.rs|PROGRAM.rt [-o FILE.wasm]
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { compile } from './compile.mjs';
import { tool } from './tool.mjs';

const [compilerPath, generatorPath, libraryPath, program, flag, output] = process.argv.slice(2);
const start = performance.now();
const tools = {
  compiler: new WebAssembly.Module(readFileSync(compilerPath)),
  generator: new WebAssembly.Module(readFileSync(generatorPath)),
};
const library = {};
for (const name of readdirSync(join(libraryPath, 'lib'))) library[`lib/${name}`] = readFileSync(join(libraryPath, 'lib', name));
const loaded = performance.now() - start;

const built = compile(tools, library, readFileSync(program, 'utf8'), program.endsWith('.rs') ? 'main.rs' : 'main.rt');
const times = Object.entries(built.times).map(([name, time]) => `${name} ${time.toFixed(0)} ms`).join(', ');
const memory = Object.entries(built.memory).map(([name, size]) => `${name} ${(size / 2 ** 20).toFixed(0)} MiB`).join(', ');
process.stderr.write(`load ${loaded.toFixed(0)} ms, ${times}; linear memory: ${memory}\n`);
if (!built.ok) {
  process.stderr.write(built.message);
  process.exit(1);
}
if (flag === '-o') writeFileSync(output, built.module);
const ran = tool(new WebAssembly.Module(built.module), { args: ['main'] });
process.stdout.write(ran.stdout);
process.stderr.write(ran.stderr);
process.exitCode = ran.status;
