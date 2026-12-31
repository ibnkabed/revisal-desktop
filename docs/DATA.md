# Where Revisal Desktop keeps your data

Everything is in one folder of your own account: `%LOCALAPPDATA%\Revisal Desktop` on Windows,
`~/Library/Application Support/Revisal Desktop` on Mac.
The Microsoft Store copy keeps it inside its own package folder, and Windows deletes it when the app is removed.

| Item | What it holds |
|---|---|
| `revisal.json` | the reviews with your answers, the books' names and units, the questions already seen, saved explanations, settings |
| `books/` | each PDF, whole, exactly as you added it |
| `texts/` | the text read from the units' pages, so that it is not read again |
| `logs/` | what went wrong, without your books or answers |

AI keys are not in these files: Windows Credential Manager or the macOS Keychain keeps them.

If `revisal.json` is ever damaged, it is kept beside the new one as `revisal-damaged-…`, and what can be read from it is used.
A backup, made from the settings, is one file with the data, the books and the texts, and no keys.
