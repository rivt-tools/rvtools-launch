# rivt Tools

A launcher for engineering tools that each live in their own folder (usually their
own git repo). Double-click `tool-launcher-new.pyw` (or run `python tool_launcher.py`)
to open it.

## How tools are organized

Each tool is a folder next to the launcher, named `<prefix>-<name>`:

```
rivt-tools/
    tool-launcher-new.pyw     the launcher (tool_launcher.py is the same file)
    logo.png                  logo shown in the launcher (click opens https://rivt.info)
    struct-colrebar/          category "struct", tool "colrebar"
    struct-devlen/
    geotech-retload/
    dwg-welddxf/
    ...
```

- **Category** = the text before the first hyphen, exactly as written (`struct`, `geotech`, `dwg`).
  Capitals count: `Struct-` and `struct-` are different categories.
- **Button label** = the text after the hyphen, exactly as written (`colrebar`).
- Folders without a hyphen are ignored.

## Adding, removing and renaming tools

- **Add**: copy or `git clone` the tool's folder next to the launcher with a `<prefix>-<name>`
  name, then press F5 (or go back to the category screen). A new prefix makes a new category.
- **Remove**: move or delete the folder.
- **Rename / recategorize**: rename the folder.

## rivt-tool.json

Each tool folder can carry a `rivt-tool.json` (commit it with the repo):

```json
{
  "description": "One or two sentences shown next to the button.",
  "script": "main_script.py",
  "kind": "python"
}
```

| Key | Meaning |
|---|---|
| `description` | Text shown next to the button |
| `script` | The file the button starts, relative to the tool folder |
| `kind` | `python` (run it), `open` (open with the default program) or `folder` (open the tool's folder) |
| `args` | Optional command-line arguments; `{file}` asks for a file when the tool starts |
| `python` | Optional path to a specific `python.exe` for this tool |

Without the file, the description comes from the main script's docstring, and the main
script is found automatically when the folder has only one runnable script. If there is
more than one, the launcher asks the first time and saves the choice. **Edit...** on a tool
(right-click, or its `...` button) writes the file for you.

## Using the launcher

- Click a category, then a tool's button to start it. Each tool runs in its own process.
- If a tool stops within a few seconds of starting (for example a missing package), its
  error is shown in a message box.
- **Filter** on the category screen searches the tools in every category.
- **Esc** or the mouse **Back** button returns to the categories; mouse **Forward**
  reopens the last category; **F5** rescans the folders.
- A tool whose main script is missing is shown in red.
- Replace `logo.png` to change the logo; the launcher picks up the new file within a few seconds.
  The link it opens is `LOGO_URL` near the top of `tool_launcher.py`.

## Requirements

Python 3.9+ with Tkinter (included with the python.org installers for Windows and macOS).
If Pillow is installed it is used to scale the logo smoothly; otherwise nothing else is needed.
Individual tools list their own requirements in their README.
