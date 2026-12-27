# Decompiler for Python 3.13

Rebuilds the source of a `.pyc` made by Python 3.13 and proves it: the result is compiled again and every
code object is compared with the original. The `.pyc` is read, never run.

    uv run --python 3.13 --no-project tools/decompile/decompile.py <file.pyc> <out.py>

It ends with 0 only when everything matches. Needs nothing installed besides Python 3.13.

- `posdec.py` rebuilds the source. Expressions come from following the stack; the nesting of the blocks comes
  from the source columns that the bytecode keeps.
- `proof.py` compares. It ignores line numbers, NOPs and paired loads and stores, which depend only on how
  statements share lines.

**It is not general.** It covers what plain scripts use. `yield from`, annotations, generics and some shapes of
conditions stop it with a message: of 22 modules of the standard library it rebuilt 4 whole. Comments are not in a `.pyc`.

Do not commit what it recovers from someone else's program.
