# Prompt library: rules and capabilities

This is the complete set of rules for writing, organizing, including and
rendering prompts with `equityresearch/prompts/library.py`.

Each rule has an ID (`H2`, `I5`, ...). The test for a rule is named after it:
`test_h2_...` in `tests/unit/test_prompts.py`. If you change a rule, change
its test, and the other way round.

Errors fall into two groups:

- **Load time:** raised when the library is built (`prompt_library()` or
  `PromptLibrary(path)`). These are mistakes in the prompt files: bad headers,
  bad syntax, unknown names. You see them in tests or at startup, before any
  user request.
- **Render time:** raised by `render()` when the **data** for one request
  breaks a rule, for example a comparison gets `None` or a string where a
  number was expected. The code that builds the variables has to fix these.

| Section | Prefix | Covers |
|---|---|---|
| [1. Files and loading](#1-files-and-loading) | F | Where prompts live, how they are found and validated |
| [2. Header](#2-header) | H | The `<!-- -->` block at the top of each file |
| [3. Body](#3-body) | B | What is sent to the LLM and which tags are special |
| [4. Variables](#4-variables) | V | Passing data in |
| [5. Includes](#5-includes) | I | Composing prompts out of other prompts |
| [6. Scopes](#6-scopes) | S | Variants of one prompt (formal or casual, short or long, ...) |
| [7. Conditionals](#7-conditionals) | C | Showing or hiding parts depending on data |
| [8. Condition expressions](#8-condition-expressions) | X | `#or[...]`, `#and[...]` and comparisons inside `{{#if ...}}` |
| [9. Retrieval API](#9-retrieval-api) | A | Python calls to load and render |
| [10. Errors](#10-errors) | E | What fails, when, and with which exception |

---

## Full example

`equityresearch/prompts/templates/research/context.md`:

```markdown
<!--
name: context
description: Per-request context for the research agent.
variables:
  - ticker
optional:
  - date
  - weekday
  - location
  - custom_instructions
-->
Ticker under research: {ticker}
{{#if date}}Current date: {{date}}{{#if weekday}} ({{weekday}}){{#endif}}{{#endif}}
{{#if location}}User's approximate location: {{location}}{{#endif}}
{{#if custom_instructions}}
Custom instructions:
{{custom_instructions}}
{{#endif}}

{research_guidelines}
```

```python
from equityresearch.prompts import prompt_library

prompt = prompt_library().render(
    "context",
    variables={"ticker": "INFY", "date": "2026-12-01"},
)
```

```text
Ticker under research: INFY
Current date: 2026-12-01

- Base every claim on retrieved documents, market data or web search results.
- ...
```

`location` and `custom_instructions` weren't given, so their lines are gone.
`{research_guidelines}` is another file, included in place.

---

## 1. Files and loading

| ID | Rule |
|----|------|
| **F1** | A library is **one directory**. Every `*.md` file under it, at any depth, is a prompt (also called a *fragment*). Other files are ignored. The directory must exist, otherwise `NotADirectoryError`. |
| **F2** | Files are read as **UTF-8**. |
| **F3** | A prompt's identity is its header's `name` (+ `scope`), **not** its file name or folder. Folders exist only to keep things organized and to narrow a library (F6). |
| **F4** | Names are **global inside one library**: `research/a.md` and `common/a.md` can't both say `name: a` with the same scope. |
| **F5** | The **whole library is validated when it loads**, including prompts nothing uses yet. One broken file makes the whole load fail, so a mistake can't hide until runtime. |
| **F6** | A library only sees its own directory. `prompt_library()` loads all of `prompts/templates/`, while `prompt_library("research")` loads only `templates/research/`, and its prompts can't include anything outside that folder. |

## 2. Header

Every file starts with a header:

```markdown
<!--
name: equity_analyst
scope: default
description: System prompt for the equity research agent.
variables:
  - today
optional:
  - location
-->
```

| ID | Rule |
|----|------|
| **H1** | The file must **start** with `<!--`. Only whitespace or blank lines may come before it. Anything else before it is an error. |
| **H2** | The header ends at the **first** `-->`. **Never write `-->` inside a header value.** The header would end there, and the rest would silently become part of the prompt sent to the LLM. The whole header may also be on one line: `<!-- name: a -->`. |
| **H3** | One `key: value` per line. Keys are case-insensitive (`Name:` = `name:`). Whitespace around keys and values is ignored. The value is everything after the **first** colon, so `description: Note: x` keeps `Note: x`. Blank lines are ignored. |
| **H4** | **No comments and no multi-line values.** Every non-blank line must be a `key: value` line or a list item (H8). `# note` or a wrapped second description line is an error. A wrapped line that happens to contain a colon becomes an unknown key (H5) and is silently ignored. |
| **H5** | Known keys: **`name`** (required, non-empty), **`scope`** (optional; missing or empty means `default`, see S1), **`description`** (optional free text for humans, never sent to the LLM), and the lists **`variables`** and **`optional`**. Other keys (`owner:`, `version:`) are allowed and ignored. |
| **H6** | If a key such as `name` appears twice, the **last one wins**. Don't do this. |
| **H7** | Values may be wrapped in matching quotes, `'...'` or `"..."`, which are removed. |
| **H8** | List keys (`variables:`, `optional:`) have **nothing after the colon**. Items go on the following lines as `- item`, with any indentation, and the space after `-` is optional. Blank lines between items are fine. The list ends at the first line that isn't an item. Writing the same list key again adds to the list. |
| **H9** | List items are names made of `A-Z a-z 0-9 _` that don't start with a digit. No duplicates within a list, and no name may be in **both** `variables:` and `optional:`. |
| **H10** | To be **includable**, a `name` must follow the same pattern as H9. Other names (`my-frag`, `Equity Analyst`) load and can be rendered directly, but `{my-frag}` is never recognized as an include and stays literal text. **Use `snake_case` names.** |
| **H11** | `(name, scope)` is unique across the library (F4). `scope: default` is the same as leaving `scope` out. |

## 3. Body

| ID | Rule |
|----|------|
| **B1** | The body is everything after `-->`, with leading and trailing whitespace stripped. An empty body is allowed and renders as `""`. |
| **B2** | The body is sent to the LLM **exactly as written**, apart from the tags in B3. Markdown, HTML comments, JSON and code are not touched. **An `<!-- comment -->` in the body reaches the LLM.** |
| **B3** | These are the only special tags. Everything else is literal text. |

| Tag | Meaning | Rule |
|---|---|---|
| `{name}` standing alone, `name` declared in this file's header | variable | V2 |
| `{name}` standing alone, not declared | include another prompt | I1 |
| `{{name}}` | variable, anywhere | V3 |
| `{{#if condition}}` / `{{else}}` / `{{#endif}}` | conditional block | C1, X1–X12 |

Any other tag starting with `{{#` or `{{/` is a load-time syntax error. A
`{{` that isn't followed by one of these (JSON like `{{"a": 1}}`) is
literal text.

## 4. Variables

| ID | Rule |
|----|------|
| **V1** | Declare data that's always present under `variables:` (**required**) and data that may be missing under `optional:`. A variable can't be used without being declared in the header of the file that uses it. |
| **V2** | `{name}` is replaced only when it **stands alone**: before it a space, a newline or the start of the body, and after it a space, a newline or the end of the body. Braces touching anything else stay literal: `{who}.`, `({who})`, `x{who}`, `{"a": 1}`. A tab doesn't count as a separator. |
| **V3** | `{{name}}` (also `{{ name }}`) inserts a variable **anywhere**, next to punctuation or mid-word. It must be declared, and it is **never** an include. `{{` followed by something that isn't a name (`{{"a": 1}}`, `{{ two words }}`) stays literal. **Use `{{name}}` inside sentences.** |
| **V4** | Whether a token is a variable or an include depends on the **file it's written in**. `{b}` is a variable in a file that declares `b` and an include of prompt `b` in any other file. A declared variable shadows a prompt of the same name in that file only. |
| **V5** | Variables are **one namespace for the whole render**. The root prompt and every included prompt see the same value for a name. You can't pass different values to different includes. |
| **V6** | The **required set** of a render is the union of `variables:` across the root and **every reachable include**. That includes includes inside a false `{{#if}}`, and variables the body never actually uses. The **optional set** is the union of `optional:` minus anything required somewhere. |
| **V7** | `render()` must receive **every required variable** and **nothing outside required plus optional**. Otherwise it raises `PromptVariableError`, which lists what's needed and what's accepted. |
| **V8** | A missing or `None` optional variable renders as `""`. Other values go through `str()`, so pass lists and numbers already formatted (`", ".join(tools)`). |
| **V9** | Inserted values are **never scanned again**. A value containing `{{x}}`, `{frag}` or `{{#if}}` comes out literally, so user text can't inject tags. |

## 5. Includes

An include puts another prompt's rendered text in place:

```markdown
You are an equity research analyst.

{research_guidelines}
```

| ID | Rule |
|----|------|
| **I1** | `{name}`, standing alone as in V2, where `name` is **not** a variable declared in the current file, includes the prompt called `name`. |
| **I2** | **Who can be included:** any prompt in the **same library** (any subfolder, F6) whose name follows H10. **Any prompt may include any other**, as long as that doesn't create a cycle (I8). There's no access control or ordering between folders. |
| **I3** | The standalone rule applies: `See: {b}` and `- {b} -` include, but `{b}.` and `({b})` stay literal. A token that stays literal is **not checked**, so a typo glued to punctuation won't raise an error. **Put includes on their own line.** |
| **I4** | Including a name that doesn't exist fails at **load** (`PromptFormatError`). |
| **I5** | The inserted text is the included prompt's **rendered body**, which is already stripped (B1), so it has no leading or trailing blank lines of its own. Spacing around it comes from the including file. Leave a blank line before and after for a separate paragraph. |
| **I6** | An included prompt renders with the **same variables** (V5). Its own conditionals and blank-line cleanup (C5) apply to its output before it's inserted. |
| **I7** | Includes nest to any depth, and the same prompt may be included any number of times. It's rendered once per `render()` call and the result is reused. |
| **I8** | **No cycles**: a prompt may not include itself, directly or through others. Cycles through single-scope prompts fail at load. Cycles that only appear with a particular scope choice fail when you render with that choice (S5). |
| **I9** | Includes take **no arguments**. To vary what an include says, use a scope (section 6) or variables and conditionals inside it. |
| **I10** | An include inside a false `{{#if}}` isn't rendered, but its **required variables are still required** (V6). If that's not what you want, make them `optional:` in the included prompt. |

## 6. Scopes

Scopes give one prompt name several variants:

```text
tone_formal.md   ->  name: tone   scope: formal
tone_casual.md   ->  name: tone   scope: casual
```

| ID | Rule |
|----|------|
| **S1** | `scope` is any string. Missing or empty means `default`. |
| **S2** | A name with **one** scope is included and rendered without any extra arguments. |
| **S3** | A name with **several** scopes is **ambiguous**. Every render whose tree includes it must choose one with `scopes={"tone": "casual"}`, or it raises `PromptResolutionError`. |
| **S4** | One choice per name per render: `scopes={"tone": "casual"}` applies to **every** place `{tone}` is included in that render. |
| **S5** | To render a multi-scope name **directly**, pass `scope=`. `scope=` affects only the prompt you render; if that same name is included deeper in the tree, `scopes=` decides which variant is used there. |
| **S6** | Naming a scope that doesn't exist raises `PromptResolutionError`. Entries in `scopes=` for names the tree doesn't use are **ignored**. |
| **S7** | **Maintenance rule:** adding a second scope to a name that had one makes every include of it ambiguous. Each render that reaches it must start passing `scopes=`, so search for the name before adding a variant. |

## 7. Conditionals

```text
{{#if condition}} ... {{#endif}}
{{#if condition}} ... {{else}} ... {{#endif}}
```

`condition` is a variable name, a comparison, or an `#or[...]` / `#and[...]`
group. See section 8 for what a condition may contain.

| ID | Rule |
|----|------|
| **C1** | `{{#if cond}}` keeps its first branch when `cond` is true, otherwise the `{{else}}` branch, or nothing. Blocks open with `{{#if ...}}` and **close with `{{#endif}}`**. `{{/if}}` is a load-time syntax error. Blocks nest. Spaces inside the simple tags are fine (`{{ else }}`, `{{ #endif }}`). |
| **C2** | A **bare variable name** as the condition (`{{#if location}}`) tests whether it has a value. **Falsy:** missing, `None`, `False`, `0`, `""`, whitespace-only strings, and empty lists, dicts and sets. **Truthy:** everything else, including the string `"0"` and `[0]`. A bare name never raises, even when the variable is missing. |
| **C3** | If a block **takes up a whole line** (it opens at the start of the line and closes at its end) and renders empty, the **whole line is removed**, newline included. A block in the middle of a line just disappears and leaves the text around it: `A {{#if x}}B{{#endif}} C` gives `A  C`. |
| **C4** | A line holding **only** `{{#if ...}}`, `{{else}}` or `{{#endif}}` (plus whitespace) is removed, so multi-line blocks leave no tag lines behind. Indentation of the content lines is kept. |
| **C5** | In a prompt that uses at least one block, runs of two or more blank lines collapse to one, and leading and trailing newlines are trimmed. Prompts without blocks are rendered exactly as written. |
| **C6** | Variables and includes work inside blocks. See I10 for the variables of hidden includes. |
| **C7** | Block mistakes fail at **load** with `PromptSyntaxError`: an `{{#if}}` that's never closed, a stray `{{#endif}}` or `{{else}}`, a second `{{else}}`, `{{/if}}`, or any other `{{#...}}` or `{{/...}}` tag (`#each`, `#unless`, ...). An undeclared variable in a condition raises `PromptFormatError` (X7). |
| **C8** | Worked example: a context block where every line is optional. See the `test_c8_*` tests for the exact output when nothing, some, or all values are given. |

## 8. Condition expressions

```text
{{#if location}}                                       variable has a value (C2)
{{#if price>100}}                                      comparison
{{#if market=="NSE"}}                                  comparison with a fixed string
{{#if #or[date user_name language]}}                   any of them is true
{{#if #and[ticker price>0]}}                           all of them are true
{{#if #or[#and[a b] market!="BSE"]}}                   groups nest
{{#if #or[
    date user_name language location
    model_name knowledge_cutoff memory
]}}                                                    a tag may span lines
```

| ID | Rule |
|----|------|
| **X1** | **Where:** conditions exist only inside `{{#if ...}}`. Write at least one space after `#if`. The tag ends at the first `}}` that isn't inside quotes, so it may span several lines. |
| **X2** | **What:** exactly one condition per `{{#if}}`, which is one of: a variable name (C2), a comparison (X3), or a group (X5). To test more than one thing, wrap them in `#or[...]` or `#and[...]`. `{{#if a b}}` is an error. |
| **X3** | **Comparison:** `left OP right`, with operators `==` `!=` `>` `<` `>=` `<=`. **No spaces anywhere in a comparison:** write `price>100`, not `price > 100`. The only exception is inside a quoted string (`name=="Ana Lee"`). Use one operator per comparison: `a<b<c` is an error, so write `#and[a<b b<c]`. A single `=` is an error (use `==`). |
| **X4** | **Operands:** a declared variable, a number (`100`, `-2.5`; digits with an optional `-` and decimal part), or a quoted string (`"NSE"` or `'NSE'`, with no escapes, and it can't contain its own quote character). At least one side must be a variable: `1<2` is an error. A fixed value alone (`{{#if 5}}`) isn't a condition. |
| **X5** | **Groups:** `#or[...]` and `#and[...]`, with no space before `[`. Items are separated by whitespace (spaces or newlines). There must be at least one item. Items can be any condition, including other groups, nested to any depth. `(or a b)`, `#xor[...]`, `#not` and anything else starting with `#` are errors. |
| **X6** | **Syntax errors are found at load** and raise `PromptSyntaxError` (a `PromptFormatError`). The message gives `file.md:LINE`, what's wrong, and the tag, for example `context.md:13: spaces are not allowed inside a comparison (near '>'); write it as a>b in '{{#if a > b}}'`. |
| **X7** | Every variable in a condition must be declared in this file's header (`variables:` or `optional:`), otherwise `PromptFormatError` at load. |
| **X8** | **Render time:** if a variable used in a **comparison** wasn't passed, or is `None`, `render()` raises `PromptConditionError` (a `PromptVariableError`). A bare name (C2) and bare names inside groups still use truthiness and never raise. |
| **X9** | **Render time:** both sides of a comparison must be **numbers** (`int`, `float`, `Decimal`; `bool` doesn't count) or both **strings**. Otherwise `render()` raises `PromptConditionError`: `"120"` vs `100`, `5` vs `"NSE"`, `True` vs `1`, and lists all raise. Numbers compare by value. Strings compare as text (case-sensitive, character by character), so `"10" < "9"` is true. Pass numbers as numbers. |
| **X10** | **Evaluation:** inside a group, **every item is evaluated**, with no short-circuit. `#and[price price>1]` still raises when `price` is missing. To check that a value exists before comparing it, **nest** the blocks: `{{#if price}}{{#if price>1}}...{{#endif}}{{#endif}}`. Conditions inside a branch that isn't rendered are never evaluated. |
| **X11** | `#or[...]` is true when at least one item is true, and `#and[...]` when all items are true. |
| **X12** | All the line rules (C3–C5) work the same for expressions as for bare names. |

## 9. Retrieval API

```python
from equityresearch.prompts import PromptLibrary, load_prompt, prompt_library
```

| ID | API | What it does |
|----|-----|--------------|
| **A1** | `prompt_library(*subdirs)` | A cached `PromptLibrary` rooted at `settings.prompts_dir` (`equityresearch/prompts/templates`), or a subfolder of it (F6). **This is the normal entry point.** |
| **A2** | `lib.render(name, *, scope=None, variables=None, scopes=None) -> str` | Renders a prompt and everything it includes. |
| **A3** | `lib.names()`, `lib.scopes(name)`, `lib.header(name, scope=None)` | Lists names, lists a name's scopes (`[]` if unknown), and returns the parsed `PromptHeader` (`name`, `scope`, `description`, `variables`, `optional`, `declared`). |
| **A4** | `lib.required_variables(name, ...)`, `lib.optional_variables(name, ...)` | What `render()` will need or accept for this prompt, across the whole include tree (V6). They take the same `scope=` and `scopes=` as `render()`. |
| **A5** | — | Only headers stay in memory. `render()` **re-reads bodies from disk**, so a body edit shows up on the next render. Header edits (new variables, a rename, a new file) need a fresh library, because checks run at load (F5): call `prompt_library.cache_clear()` or restart. |
| **A6** | `load_prompt(group, name)` | Returns the **raw** text of `<prompts_dir>/<group>/<name>.md`, header included, with nothing rendered. Here `name` is the **file name**, not the header name. Raises `FileNotFoundError` if the file is missing. Use it only when you need the file as-is. |
| **A7** | — | The bundled templates must always load and render. The test suite renders `equity_analyst` to check this. |

## 10. Errors

| ID | Exception | When | Raised at |
|----|-----------|------|-----------|
| **E1** | `NotADirectoryError` | The library root doesn't exist (F1). | load |
| **E2** | `PromptFormatError` (a `ValueError`) | Header problems (H1–H11), duplicate `(name, scope)`, unknown include (I4), undeclared variable in `{{x}}` or in a condition (X7). | load |
| **E2** | `PromptSyntaxError` (a `PromptFormatError`) | Bad tags and blocks (C7) and bad conditions (X1–X6). The message gives `file.md:LINE`. | load |
| **E3** | `PromptResolutionError` (a `ValueError`) | Unknown prompt name or scope, ambiguous include without `scopes=` (S3), include cycle (I8). | load (cycles) or render |
| **E4** | `PromptVariableError` (a `ValueError`) | Missing required or unexpected variables (V7). | render |
| **E4** | `PromptConditionError` (a `PromptVariableError`) | A comparison got a missing or `None` value (X8) or mismatched types (X9). | render |

Every message names the file or prompt involved.

---

## Not supported

These are deliberately left out. Build the value in Python before rendering
instead.

- Loops (`#each`), `#unless`, `#not`, `else if` (nest an `{{#if}}` inside `{{else}}` instead).
- `in`, `contains`, arithmetic (`a+b>c`), or anything beyond the six
  comparison operators.
- Filters or formatting (`{{date | upper}}`).
- Arguments to includes (I9) or includes chosen by a variable's value (use scopes).
- Escaping: there's no way to write a literal standalone `{name}` when `name`
  is a declared variable or a prompt name. Make the braces touch a character,
  for example `` `{name}` ``.
- Comments that stay out of the LLM prompt. Put notes in `description:`.

## Checklist for a new prompt

1. Give it a unique `snake_case` `name` (H10, F4). Add `scope` only for real
   variants, and check who includes the name first (S7).
2. Write a one-line `description:` with no `-->` in it (H2).
3. List always-present data under `variables:` and maybe-missing data under
   `optional:` (V1). Don't declare variables you don't use (V6).
4. Wrap every line that uses an optional value in `{{#if x}} ... {{#endif}}` (C3).
   Write comparisons without spaces (`price>100`), and group several
   conditions with `#or[...]` / `#and[...]` (X3, X5). Nest blocks to check
   that a value exists before comparing it (X10).
5. Use `{{x}}` inside sentences (V3), and put each `{include}` on its own line
   (I3).
6. Run `uv run pytest tests/unit/test_prompts.py`. Loading the library checks
   every template (F5, A7).
