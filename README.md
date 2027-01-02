# Callweft

[По-русски](README.ru.md) · Version 0.1.0 · [MIT license](LICENSE)

**Use Callweft in Codex** · [Install the desktop plugin](https://github.com/justkamalov/codex-plugins#callweft) from the [Callweft & Frameproof catalog](https://github.com/justkamalov/codex-plugins).

**A customer clicked once and got two orders. Which file would you open first?**
Give Callweft a few words from the report. It looks for matching names in your code and points you to the order function, the button handler and a related test.

Callweft runs in a terminal on your computer. It reads Python, JavaScript and TypeScript files without running the project. You can use it offline with Python alone. No account, model or API key is needed.

![The click handler and the test both import the same order function.](overview.png)

See how Callweft [finds the test for a one-frame caption glitch](examples/frameproof.md) in [Frameproof](https://github.com/justkamalov/frameproof), our local video checker.

## 1. Open the project folder

Start with the tiny shop in the archive. You can leave your own code out of this first run.

1. Extract the entire ZIP into a local folder. Find `callweft.py` and make sure the `examples` folder is next to it.
2. **On Windows**, click the address bar in that File Explorer window, type `powershell` and press Enter. **On macOS or Linux**, open a terminal in that folder. You can also type `cd` followed by a space, drag the folder into the terminal and press Enter.
3. Paste the line below into the terminal and press Enter to check your Python version.

```sh
python --version
```

Use [Python 3.11 or newer](https://www.python.org/downloads/). If the command is missing, try `py --version` on Windows or `python3 --version` on macOS and Linux. Use whichever name worked in place of `python` throughout this guide. Reopen your terminal after installing Python.

## 2. Look up an order

Paste the whole line. The folder comes first, followed by the words you want to find.

```sh
python -I -B -S callweft.py examples/shop "submit order twice on click"
```

You should see three results in the same window.

```text
Indexed 6 | skipped candidates 0
checkout/orders.py:4  submit_order  [imported by checkout/ui.py:1]
checkout/ui.py:4  on_click  [line 1 imports checkout/orders.py]
tests/test_orders.py:4  test_twice  [line 1 imports checkout/orders.py]
```

## 3. Read the results

`Indexed 6` means Callweft read six files. The number after a file name is a line number. Open these files in your editor.

| Where to look | What to check |
| --- | --- |
| [orders.py](examples/shop/checkout/orders.py), line 4 | `submit_order` creates the order. Start here. |
| [ui.py](examples/shop/checkout/ui.py), line 4 | `on_click` handles a click. Line 1 brings in `submit_order` from another file. This is an import. |
| [test_orders.py](examples/shop/tests/test_orders.py), line 4 | `test_twice` compares the results of calling the same function twice. |

The diagram shows the two import locations on the right. The main result for each file points to the function definition. Use these as places to investigate. An import alone cannot tell you what caused a bug.

## 4. Try another search

Look up the shop's cart calculation.

```sh
python -I -B -S callweft.py examples/shop cartTotal
```

The first result should be `web/cart.ts:1`. The next line points to a file that imports that module.

To search your own project, replace `examples/shop` with a folder of source files. For example, use `"my-app"` if that folder sits next to `callweft.py`. Otherwise paste the full path in quotes. Start with a function you already know.

- For a compound identifier use `submit_order` or `cartTotal`. To search for the parts separately, try `"cart total"`.
- A small built-in dictionary maps common Russian words to English code terms. Try `"Двойная отправка заказа при нажатии кнопки"` on the shop. If the dictionary misses a word, use its English equivalent.
- Keep `-I -B -S` in the commands. These flags limit the effect of local Python settings, prevent bytecode cache writes and skip automatic loading of the `site` module.

## If something goes wrong

| What you see | What to try |
| --- | --- |
| `can't open file` | Extract the ZIP first. Open the terminal in the folder that contains `callweft.py`. |
| `No match` | Try one known name from the code. Check that the folder contains files of a supported type. |
| `Check the local folder` | Pick an existing local folder. Avoid `..`, network paths, hidden folders, filesystem roots and your entire home folder. |
| `limited coverage` | The search reached a limit. Try a smaller folder. |
| `skipped candidates` above zero | Check file sizes, UTF-8 encoding and Python syntax. Files filtered by name or extension do not contribute to this count. |

## What stays on your computer

Callweft reads files locally, makes no network requests and writes no persistent index. Reports include relative paths and identifiers. They omit code snippets, string values, absolute paths and the query. Review names before sharing a report. Your shell may keep a history of commands.

Choose a trusted local copy that will stay unchanged during the scan. Git ignore rules do not apply. Callweft skips dot entries, links, many configuration names and common build and dependency folders. These filters cannot reliably detect secrets.

<details>
<summary>Options, limits and tests for developers</summary>

```sh
python -I -B -S callweft.py examples/shop "submit order" --limit 3
python -I -B -S callweft.py examples/shop cartTotal --json
python -I -B -S test_callweft.py
```

- Queries accept 1–400 characters. `--limit` selects 1–50 files and defaults to 8.
- `--json` emits UTF-8. Each result has a relative `path`, optional `symbol` and one-based `line`, and at most one `relation`. For `imports` the import line belongs to the current file. For `imported_by` it belongs to the named neighbor.
- Exit status 0 means a match, 1 means no match, 2 means invalid input or a root error.
- Python uses the standard AST. Simple JS, JSX, TS, TSX and MJS declarations and one-line relative ES imports use line patterns. Queries rank identifier and file name matches, then include direct neighbors. Ties resolve by path. One top symbol per file. Multiline imports, JS comments, dynamic loading, package aliases and complex module layouts can lead to missing or imprecise matches. Import resolution tries standard lowercase suffixes.
- Limits are 20,000 entries, 14 directory levels, 640 indexed files, 16 MiB of input and 256,000 bytes per file. Each file contributes at most 200 symbols and 200 import references. `partial` flags a traversal or outline limit.

</details>

[How to contribute](CONTRIBUTING.md) · [MIT license](LICENSE)
