#!/usr/bin/env python3
"""Check the actual event patch, never a shallow checkout's entire tree."""
import os
import re
import subprocess


def git(*args, **kwargs):
    return subprocess.run(['git', *args], text=True, **kwargs)


def main():
    head = git('rev-parse', '--verify', 'HEAD', capture_output=True, check=True).stdout.strip()
    base = os.environ.get('PATCH_BASE_SHA', '')
    if base and not re.fullmatch(r'0+', base):
        if not re.fullmatch(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}', base):
            raise RuntimeError('Invalid patch base SHA')
        result = git('cat-file', '-e', base + '^{commit}', capture_output=True)
        if result.returncode:
            raise RuntimeError('Patch base history missing; checkout with fetch-depth: 0')
    else:
        parent = git('rev-parse', '--verify', 'HEAD^', capture_output=True)
        if not parent.returncode:
            base = parent.stdout.strip()
        else:
            shallow = git('rev-parse', '--is-shallow-repository', capture_output=True, check=True)
            if shallow.stdout.strip() == 'true':
                raise RuntimeError('Parent history missing; checkout with fetch-depth: 0')
            base = git('mktree', input='', capture_output=True, check=True).stdout.strip()
    print('Checking whitespace in patch ' + base + '..' + head, flush=True)
    return git('diff', '--no-ext-diff', '--check', base, head).returncode


if __name__ == '__main__':
    raise SystemExit(main())
