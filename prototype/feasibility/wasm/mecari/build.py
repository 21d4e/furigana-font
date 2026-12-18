# Builds mecari.wasm: the public demo's mecari_wasm_wrapper.wasm with shim.c linked in, so that it needs no
# JavaScript. usage: python3 build.py demo.wasm out.wasm [-DHB] [--memory-pages N]
#   --memory-pages: the memory's size, fixed (the demo starts with 1024 pages and grows; loading the model needs
#   about 1088 here, as the .xz of store_xz.py).
#   needs clang (wasm32), wasm-ld and binaryen's wasm-merge on PATH (or BINARYEN=dir).
# Steps:
#   1. invokes.h from the demo's invoke_* imports; compile shim.c with its data and stack at the demo's heap start.
#   2. the demo: its WASI imports are renamed to "env" (shim.c has them all); its brk variable (where malloc's
#      heap starts) moves past shim.c's data and stack.
#   3. wasm-merge: the demo is "main", shim.c is "env".
#   4. the HarfBuzz functions shim.c imports (module "hb") become "env"; only shim.c's API stays exported (HarfBuzz
#      refuses a module that exports malloc and free, or __wasm_call_ctors).
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wasmtool as W

HERE = os.path.dirname(os.path.abspath(__file__))
# Found in the demo (emscripten 7.0.5 build on google.github.io/mecari, 3,898,491 bytes): sbrk() keeps the break
# in the u32 at SBRK_VAR, which starts at HEAP_BASE, the top of the demo's stack.
SBRK_VAR, HEAP_BASE = 1119912, 1201984
SHIM_STACK = 64 * 1024

args = sys.argv[1:]
demo, out = args[0], args[1]
defines = [a for a in args[2:] if a.startswith('-D')]
pages = int(args[args.index('--memory-pages') + 1]) if '--memory-pages' in args else None
binaryen = os.environ.get('BINARYEN', '')
tool = lambda n: os.path.join(binaryen, n) if binaryen else n
tmp = out + '.d'
os.makedirs(tmp, exist_ok=True)

d = open(demo, 'rb').read()
inv = sorted({f for m, f, k, _ in W.import_list(d) if f.startswith('invoke_')})
with open(os.path.join(tmp, 'invokes.h'), 'w') as fh:
    subprocess.run([sys.executable, os.path.join(HERE, 'gen_invokes.py')] + inv, stdout=fh, check=True)

shim = os.path.join(tmp, 'shim.wasm')
subprocess.run(['clang', '--target=wasm32', '-O2', '-nostdlib', '-fno-builtin', '-I', tmp] + defines + [
    '-Wl,--no-entry', '-Wl,--import-memory', '-Wl,--import-table', f'-Wl,--global-base={HEAP_BASE}',
    f'-Wl,-z,stack-size={SHIM_STACK}', '-Wl,--export=__heap_base', '-Wl,--strip-all',
    '-o', shim, os.path.join(HERE, 'shim.c')], check=True)
s = open(shim, 'rb').read()
top = (W.global_value(s, '__heap_base') + 15) & ~15
s = W.keep_exports(s, {f for f, k, x in W.export_list(s)} - {'__heap_base'})
s = W.rename_import_modules(s, {'env': 'main'})   # memory and table
open(shim, 'wb').write(s)

d = W.rename_import_modules(d, {'wasi_snapshot_preview1': 'env'})
d, old = W.patch_u32(d, SBRK_VAR, top)
assert old == HEAP_BASE, f'not the demo this was made for: brk starts at {old}'
# The memory does not grow (sbrk is held to it below): with its maximum no more than HarfBuzz allows, one
# instance serves every buffer, and the model loads once.
if pages:
    d = W.set_memory(d, pages, pages)
pages = W.memory_limits(d)[0]
main = os.path.join(tmp, 'main.wasm')
open(main, 'wb').write(d)

# sbrk() grows the heap up to the memory's current size, and only asks to grow the memory past it. The runtime
# puts its own heap (where HarfBuzz copies font tables) at the end of the memory, so the demo's heap would run
# into it. sbrk's `memory.size` becomes the size the memory starts with: the heap stops there.
import re
subprocess.run([tool('wasm-dis'), main, '-o', main + '.wat'], check=True)
wat = open(main + '.wat').read()
resize = re.search(r'\(import "env" "emscripten_resize_heap" \(func (\$\S+)', wat).group(1)
call = wat.index(f'(call {resize}\n')
start = wat.rindex('\n (func ', 0, call)
end = wat.index('\n (func ', call)
body = wat[start:end]
assert body.count('(memory.size)') == 1, 'not the sbrk this was made for'
wat = wat[:start] + body.replace('(memory.size)', f'(i32.const {pages})') + wat[end:]
open(main + '.wat', 'w').write(wat)
subprocess.run([tool('wasm-as'), '-all', main + '.wat', '-o', main], check=True)

merged = os.path.join(tmp, 'merged.wasm')
subprocess.run([tool('wasm-merge'), '-all', main, 'main', shim, 'env', '-o', merged], check=True)
m = open(merged, 'rb').read()
m = W.rename_import_modules(m, {'hb': 'env'})
api = {'memory', 'shape', 'mecari_alloc', 'mecari_load_step', 'mecari_analyze', 'mecari_out_len', 'mecari_log',
       'mecari_log_len', 'mecari_token_mode',
       'mecari_lattice_mode'}
m = W.keep_exports(m, api)
open(out, 'wb').write(m)
left = [(mm, f) for mm, f, k, _ in W.import_list(m)]
print(f'{out}: {len(m)} bytes; shim data+stack {HEAP_BASE}..{top}; memory {W.memory_limits(m)} pages;'
      f' imports {left}')
