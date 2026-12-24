"""Tells when Mecari's program has changed in the parts the Rust analyzer was written from.

usage: python3 check_upstream.py CLONE [REF]

CLONE is a clone of github.com/google/mecari (made there if missing, and fetched). upstream.txt names the commit the
analyzer follows and the files. Lists the changes from it to REF (default: main) and exits with 1 if there are any:
read them, follow in src/ what changes the readings model, then put the new commit in upstream.txt.
Tests, build files and the programs that only make a model (*_builder*, *_main.cc, tools/) are left out.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
URL = 'https://github.com/google/mecari'
LEFT_OUT = [':!*_test.cc', ':!*BUILD', ':!*.md', ':!*_main.cc', ':!*_builder.*', ':!*/builder/*', ':!*/tools/*',
            ':!*/testing/*', ':!*/testdata/*', ':!*_proto_to_fb.*']


def git(clone, *args):
    return subprocess.run(['git', '-C', clone, *args], check=True, capture_output=True, text=True).stdout.rstrip()


def main(clone, ref='origin/main'):
    if not os.path.isdir(clone):
        subprocess.run(['git', 'clone', '-q', '--filter=blob:none', URL, clone], check=True)
    git(clone, 'fetch', '-q', '--tags', 'origin')
    with open(os.path.join(HERE, 'upstream.txt'), encoding='utf-8') as f:
        base, *files = [x.strip() for x in f if x.strip() and not x.startswith('#')]
    gone = [p for p in files if not git(clone, 'ls-tree', '--name-only', ref, p)]
    span = f'{base}..{ref}'
    stat = git(clone, 'diff', '--stat=120', span, '--', *files, *LEFT_OUT)
    if not stat and not gone:
        print(f'program: no change in the {len(files)} followed paths up to {ref} ({git(clone, "log", "-1", "--format=%h %cs", ref)})')
        return 0
    print(f'program: Mecari has changed since {base[:7]}. Commits:')
    print(git(clone, 'log', '--format=  %h %cs %s', span, '--', *files, *LEFT_OUT))
    if stat:
        print(stat)
    for p in gone:
        print(f'  {p} is gone')
    print(f'To read them: git -C {clone} diff {span} -- <file>')
    return 1


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
