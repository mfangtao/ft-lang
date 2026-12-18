# Adoption — 3 use cases with copy-paste snippets

Concrete places FT pays off today, each with a command you can paste into a
checkout. All run on a bare Python 3 install: `git clone` the repo, then go.

相关：[blog: FT 1.4](blog/2026-12-ft-1.4.md) · [README](../README.md) ·
[wordtool](../examples/wordtool/) · [logtool](../examples/logtool/) ·
[cookbook](../ft_docs/cookbook/)

---

## Use case 1 — Log triage on a server box / 日志排查

**When:** a service misbehaves, you have a log file, and you want the shape of
the failure in one command — level counts, error rate, and the *recurring*
messages (not the noisy per-request lines).

```bash
python -m ft run examples/logtool/logtool.ft -f /var/log/app.log
```

```text
lines:   14822  parsed: 14810
   312 WARN
  1204 ERROR
errors:  1204 (8%)
span:    2026-12-18 03:00:01 .. 2026-12-18 09:12:44

top messages (-n 5):
   981 ERROR db connection timed out after #s
   210 WARN  slow query took #ms on orders
   ...
```

Drill into one level:

```bash
python -m ft run examples/logtool/logtool.ft -n 10 -l ERROR -f /var/log/app.log
```

Ad-hoc, straight from the shell (each argument is one log line):

```bash
python -m ft run examples/logtool/logtool.ft \
  "2026-12-18 10:00:01 ERROR db timeout after 30s" \
  "2026-12-18 10:00:02 ERROR db timeout after 45s"
```

Why FT here: the whole tool is ~120 lines with tests
(`python -m ft test examples/logtool`), so when your log format differs it is a
one-file edit and regeneration — not a 500-line framework.

---

## Use case 2 — Text/word stats for docs & content / 文档词频

**When:** editing READMEs, release notes, or SEO copy and you want the top
repeated terms (to spot a bloated vocabulary or verify a keyword is present).

```bash
python -m ft run examples/wordtool/wordtool.ft -n 10 -f README.md
```

```text
words:  612
unique: 240
     42 ft
     18 run
     12 test
     ...
```

Inline text and custom top-N:

```bash
python -m ft run examples/wordtool/wordtool.ft -n 3 "the quick brown fox the fox"
```

```text
words:  6
unique: 4
     2 the
     2 fox
     1 quick
```

Why FT here: ~70 lines, zero dependencies, and the same source runs on the VM
(`ft run`), compiles to standalone JS (`python -m ft build examples/wordtool/wordtool.ft`),
or to native C (`ft buildc`) when you want a single binary.

---

## Use case 3 — CSV column summary in a pipeline / 表格速览

**When:** a CSV export lands on your desk and you need per-column sums/means
*now* — not after opening a spreadsheet.

Paste this as `csvsum.ft`:

```text
F num(s){Guard(Fv(Trim(s)),null)}
F main(){
  rows=Lines(Read("data.csv"))
  hdr=Sp(rows[0],",")
  V j Rg(Z(hdr)){
    xs=[]
    V i Rg(1,Z(rows)){
      c=Sp(rows[i],",")
      T Z(c)>j { v=num(c[j]) T v!=null { P(xs,v) } }
    }
    T Z(xs)>0 {
      s=0 V x xs{s=s+x}
      O(Pad(hdr[j],12)+" n="+Sv(Z(xs))+" sum="+Sv(s)+" mean="+Sv(s/Z(xs)))
    } : {
      O(Pad(hdr[j],12)+" (text)")
    }
  }
}
```

```bash
printf 'name,qty,price\napple,3,2\npear,5,1\n' > data.csv
python -m ft run csvsum.ft
```

```text
name         (text)
qty          n=2 sum=8 mean=4
price        n=2 sum=3 mean=1.5
```

Same idea is in the cookbook as
[07_csv.ft](../ft_docs/cookbook/07_csv.ft) (`parseCsv`, row totals).
Why FT here: the script is short enough to keep in the pipeline repo, `ft check`
catches typos before the job runs, and `ft test` lets you pin the summary math
with a few `Assert`s.

---

## The pattern behind all three

| Step | Command |
|---|---|
| run | `python -m ft run tool.ft ...` |
| check before committing | `python -m ft check tool.ft` |
| pin behavior | `python -m ft test dir/` (collects `*_test.ft`) |
| ship a standalone artifact | `python -m ft build tool.ft` → `.js` · `ft buildc` → `.c` · `ft native` → exe |

If you are an LLM: hand it [ft_docs/AGENT_CARD.md](../ft_docs/AGENT_CARD.md)
and it will generate this style of FT directly.
