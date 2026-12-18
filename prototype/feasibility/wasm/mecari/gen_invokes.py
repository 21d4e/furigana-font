# Writes invokes.h: the invoke_* functions the demo's Wasm imports, done in Wasm.
# In the browser they are JavaScript: call table entry `index` inside a try, for C++ exceptions.
# Here they call the entry directly; a C++ exception traps (see __cxa_throw in shim.c).
# usage: python3 gen_invokes.py invoke_iii invoke_v ... > invokes.h
import sys

C = {'i': 'int', 'j': 'long long', 'f': 'float', 'd': 'double', 'v': 'void'}
for name in sys.argv[1:]:
    sig = name[len('invoke_'):]
    ret, args = sig[0], sig[1:]
    params = ', '.join(['int index'] + [f'{C[a]} a{k}' for k, a in enumerate(args)])
    ftype = f"{C[ret]} (*)({', '.join(C[a] for a in args) or 'void'})"
    call = f"(({ftype})(unsigned long)index)({', '.join(f'a{k}' for k in range(len(args)))})"
    body = f'{call};' if ret == 'v' else f'return {call};'
    print(f'EXPORT({name}) {C[ret]} {name}({params}) {{ {body} }}')
