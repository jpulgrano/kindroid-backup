# Kindroid Backup Script: `build_backup_crossplatform_2026.12.25.py`

*Cross-platform edition · 2026.12.25*

Turns your official Kindroid data export into a tidy, readable backup folder: one folder per Kin with its profile, chat transcript, journal, selfies, videos, and avatars, plus your group chats and an overall backup summary.

Runs from the command line on **Windows, macOS, and Linux**.

**Python 3.9+** · **Standard library only** · **No Kindroid login** · **Works offline except media downloads**

> [!NOTE]
> **🔒 Privacy first**
>
> The script runs locally on your own computer and reads your official Kindroid `.jsonl` export file.
>
> - It never logs into Kindroid and never asks for your password.
> - It uses only Python's built-in standard library, so there are zero third-party packages to install.
> - The only network activity is downloading the selfie, video, and avatar files that your export links to on Kindroid's storage server. Nothing from your backup is uploaded anywhere.

**Contents:** [Prerequisites](#prerequisites) · [Quick Start](#step-by-step-quick-start) · [Command-Line Options](#command-line-options) · [Output Folder Structure](#output-folder-structure) · [Optional Settings](#optional-settings-at-the-top-of-the-script) · [Troubleshooting](#quick-troubleshooting)

---

## Prerequisites

- **Python 3.9 or newer.** Any current Python 3 (for example 3.12 or 3.13) works; Python 2 or 3.8 and older do not. Download it from [python.org/downloads](https://www.python.org/downloads/).

  > [!TIP]
  > **Windows install tip:** On the first screen of the Python installer, check the box **Add python.exe to PATH** before clicking Install. Without it, Windows won't find the `python` command.

- **No third-party Python packages.** Everything the script imports ships with Python, so there is nothing to `pip install` to get started.

- **Optional, Windows only: `pip install tzdata`.** Windows doesn't include the timezone database Python uses for named timezones like `America/New_York`. Installing `tzdata` lets displayed times and the run date follow daylight saving exactly. Without it, the script still works: it prints a one-line warning and falls back to your PC's local time (or UTC).

- **Your official Kindroid `.jsonl` data export.** First, go to **Profile → Preferences → Data Export** in the Kindroid app or web app to generate your export file. It may take a little while for Kindroid's servers to produce it — check your email for the download link, then save the file somewhere easy to find (such as your Downloads folder). In the examples below it's called `kindroid-export.jsonl`; your real file may have a longer name, which is fine.

- **The script file itself:** `build_backup_crossplatform_2026.12.25.py`, saved in a folder you can reach from a terminal.

---

## Step-by-Step Quick Start

Pick your operating system. Each command runs in a terminal: **Command Prompt** or **PowerShell** on Windows, **Terminal** on macOS and Linux. Start by moving into the folder that holds the script, for example `cd Downloads`.

### Windows

1. **Check your Python version**

   ```bat
   python --version
   ```

   You should see `Python 3.9` or higher. If Windows says `'python' is not recognized`, try `py --version` instead (see [Troubleshooting](#quick-troubleshooting)).

2. **Optional: install timezone data**

   ```bat
   pip install tzdata
   ```

   Only needed if you want exact daylight-saving times for the chosen timezone. The script works without it.

3. **Preview with a dry run**

   Lists the folders that would be created. Nothing is written and nothing is downloaded.

   ```bat
   python build_backup_crossplatform_2026.12.25.py --export "C:\Users\USER\Downloads\kindroid-export.jsonl" --out "C:\Users\USER\Documents\Kindroid Backup" --all --dry-run
   ```

4. **Run the full backup**

   `--all` backs up every Kin and every group chat. Keep the quotes around paths, especially if a folder name has spaces.

   ```bat
   python build_backup_crossplatform_2026.12.25.py --export "C:\Users\USER\Downloads\kindroid-export.jsonl" --out "C:\Users\USER\Documents\Kindroid Backup" --all
   ```

5. **Resume an interrupted run**

   Add `--skip-existing` to skip any Kin or group whose folder already finished with `Failures: 0`. Folders that are missing or had failures are rebuilt.

   ```bat
   python build_backup_crossplatform_2026.12.25.py --export "C:\Users\USER\Downloads\kindroid-export.jsonl" --out "C:\Users\USER\Documents\Kindroid Backup" --all --skip-existing
   ```

### macOS

1. **Check your Python version**

   ```bash
   python3 --version
   ```

   You should see `Python 3.9` or higher. On macOS the command is `python3`.

2. **Preview with a dry run**

   Lists the folders that would be created. Nothing is written and nothing is downloaded.

   ```bash
   python3 build_backup_crossplatform_2026.12.25.py --export "/Users/USER/Downloads/kindroid-export.jsonl" --out "/Users/USER/Documents/Kindroid Backup" --all --dry-run
   ```

3. **Run the full backup**

   `--all` backs up every Kin and every group chat. Keep the quotes around paths, especially if a folder name has spaces.

   ```bash
   python3 build_backup_crossplatform_2026.12.25.py --export "/Users/USER/Downloads/kindroid-export.jsonl" --out "/Users/USER/Documents/Kindroid Backup" --all
   ```

4. **Resume an interrupted run**

   Add `--skip-existing` to skip any Kin or group whose folder already finished with `Failures: 0`. Folders that are missing or had failures are rebuilt.

   ```bash
   python3 build_backup_crossplatform_2026.12.25.py --export "/Users/USER/Downloads/kindroid-export.jsonl" --out "/Users/USER/Documents/Kindroid Backup" --all --skip-existing
   ```

### Linux

1. **Check your Python version**

   ```bash
   python3 --version
   ```

   You should see `Python 3.9` or higher. Most Linux distributions already include Python 3.

2. **Preview with a dry run**

   Lists the folders that would be created. Nothing is written and nothing is downloaded.

   ```bash
   python3 build_backup_crossplatform_2026.12.25.py --export "/home/USER/Downloads/kindroid-export.jsonl" --out "/home/USER/Kindroid Backup" --all --dry-run
   ```

3. **Run the full backup**

   `--all` backs up every Kin and every group chat. Keep the quotes around paths, especially if a folder name has spaces.

   ```bash
   python3 build_backup_crossplatform_2026.12.25.py --export "/home/USER/Downloads/kindroid-export.jsonl" --out "/home/USER/Kindroid Backup" --all
   ```

4. **Resume an interrupted run**

   Add `--skip-existing` to skip any Kin or group whose folder already finished with `Failures: 0`. Folders that are missing or had failures are rebuilt.

   ```bash
   python3 build_backup_crossplatform_2026.12.25.py --export "/home/USER/Downloads/kindroid-export.jsonl" --out "/home/USER/Kindroid Backup" --all --skip-existing
   ```

> [!TIP]
> **Tip: replace the placeholders.** Swap `USER` and `kindroid-export.jsonl` for your own user folder and export file name. On macOS and Linux you can drag a file from Finder or your file manager into the terminal to paste its full path. A leading `~` is understood as your home folder.

---

## Command-Line Options

These match the script's built-in help, which you can print any time with `python build_backup_crossplatform_2026.12.25.py --help` (use `python3` on macOS and Linux).

| Option | What it does | Default |
| --- | --- | --- |
| `entity_ids ...` | One or more Kin IDs (the 20-character `entity_id` values from the export) to back up just those Kins. Group chats are only included with `--all`. Required unless you use `--all` or `--summary-only`. | None |
| `--export PATH` | Path to your Kindroid `.jsonl` export file. If the file can't be found, the script stops and shows an example command. | A path saved at the top of the script (`DEFAULT_EXPORT`). Always pass `--export` unless you have edited that line. |
| `--out DIR` | Output root folder where the backup is written. The folder is created if it doesn't exist. | A path saved at the top of the script (`DEFAULT_OUT_ROOT`). Pass `--out` to choose your own folder. |
| `--all` | Process every Kin (except any listed in `EXCLUDE_IDS`) and every group chat. | Off |
| `--dry-run` | Print the folder names that would be created, then exit. No folders are written and nothing is downloaded. | Off |
| `--skip-existing` | Skip a Kin or group whose folder already exists and whose `Summary.txt` says `Failures: 0`. Useful for resuming an interrupted run. | Off |
| `--date YYYY.MM.DD` | Backup run date used in folder names, for example `--date 2026.12.25`. Handy when you want the folders to match the day the export was taken. | Today, in the timezone set by `--tz` |
| `--tz IANA_NAME` | Timezone for displayed times and the run date, for example `--tz America/Chicago`. | `America/New_York` |
| `--user-name NAME` | Label shown for your own messages in `Chat.txt` and `Chat.html`, for example `--user-name "Alex"`. | `You` |
| `--summary-only` | Only (re)write `Backup Summary - YYYY.MM.DD.txt` and `.html` from the folders already in the output folder. No Kins are processed. | Off |
| `-h`, `--help` | Show the help message and exit. | — |

### More examples (same on every platform)

Use `python` on Windows and `python3` on macOS and Linux.

Back up one or two specific Kins by ID:

```bash
python3 build_backup_crossplatform_2026.12.25.py --export kindroid-export.jsonl --out "Kindroid Backup" KIN_ID_HERE
```

Use a specific date in the folder names and a different timezone:

```bash
python3 build_backup_crossplatform_2026.12.25.py --export kindroid-export.jsonl --out "Kindroid Backup" --all --date 2026.12.25 --tz America/Chicago
```

Rebuild only the overall summary from folders that already exist:

```bash
python3 build_backup_crossplatform_2026.12.25.py --export kindroid-export.jsonl --out "Kindroid Backup" --summary-only
```

---

## Output Folder Structure

After a full `--all` run, the output folder looks like this. The date in each name is the backup run date.

```text
Kindroid Backup/
├── Luna - 2026.12.25/
│   ├── Profile.md
│   ├── Profile.html
│   ├── Chat.txt
│   ├── Chat.html
│   ├── Journal.md            only if this Kin has journal entries
│   ├── Summary.txt
│   ├── Selfies/
│   ├── Videos/
│   ├── Avatars/
│   └── raw/                  this Kin's original export lines (.jsonl)
├── Nova (a1B2c3D4) - 2026.12.25/   short ID added when two Kins share a name
├── Group Chats - 2026.12.25/
│   └── Weekend Crew/
│       ├── Chat.txt
│       ├── Chat.html
│       ├── Summary.txt
│       └── raw/
├── Backup Summary - 2026.12.25.txt
└── Backup Summary - 2026.12.25.html
```

| Item | What it is |
| --- | --- |
| `Profile.md` / `Profile.html` | The Kin's settings: name, backstory, key memories, example message, directives, and more. |
| `Chat.txt` / `Chat.html` | The full conversation in time order. The HTML version is styled like chat bubbles and links to saved media. |
| `Journal.md` | The Kin's journal entries, written only when there are some. |
| `Summary.txt` | Counts of messages, journal entries, and media, plus any download failures (`Failures: 0` means complete). |
| `Selfies/` `Videos/` `Avatars/` | Downloaded media. The folders are created even if a Kin has no files of that type. |
| `raw/` | An untouched copy of the export lines for that Kin or group, for safekeeping. |
| `Group Chats - 2026.12.25/` | One folder per group chat, written when you use `--all`. |
| `Backup Summary - 2026.12.25` | An overview of every Kin and group in the backup, as plain text and as an HTML page. |

---

## Optional Settings at the Top of the Script

You never have to edit the script to use it, but a few values near the top (under *Configuration*) can be changed in a plain text editor if you like:

- `USER_NAME`: the default label shown for you as the speaker in chat transcripts (`You`). Using `--user-name` is usually easier than editing this.
- `EXCLUDE_IDS`: Kin IDs that are never backed up, even with `--all`. Add an ID to leave a Kin out, or clear the set to back up every Kin.
- `DEFAULT_EXPORT`, `DEFAULT_OUT_ROOT`, and `DEFAULT_TZ`: the defaults used when `--export`, `--out`, or `--tz` aren't given. Passing the flags is usually easier than editing these.

---

## Quick Troubleshooting

<details open>
<summary><strong>Windows: <code>'python' is not recognized</code></strong></summary>

Windows can't find Python, usually because **Add python.exe to PATH** wasn't checked during installation. Try these in order:

- Use the Python launcher instead: `py --version`, and replace `python` with `py` in every command.
- Close and reopen the terminal after installing Python, so it picks up the new PATH.
- Re-run the Python installer, choose **Modify**, and make sure Python is added to PATH. Or reinstall from [python.org/downloads](https://www.python.org/downloads/) with the box checked.

</details>

<details>
<summary><strong>Paths with spaces, or "Could not find the Kindroid export file"</strong></summary>

Always wrap a path in double quotes when it contains spaces, for example `--out "C:\Users\USER\Documents\Kindroid Backup"`. Without quotes, the terminal splits the path at the space.

If the script says it could not find the export file, check the spelling and that `--export` points to the `.jsonl` file itself, not the folder that holds it. The error message prints the path it tried.

</details>

<details>
<summary><strong>Windows: timezone warning about <code>tzdata</code></strong></summary>

If you see a warning that the timezone is not available and suggests `pip install tzdata`, nothing is broken. The script continues using your PC's local time. To get exact daylight-saving rules for the timezone you chose, run:

```bat
pip install tzdata
```

</details>

<details>
<summary><strong>The run stopped partway, or some media failed to download</strong></summary>

Run the same command again with `--skip-existing` added. Kins and groups whose folder already finished with `Failures: 0` are skipped, and anything missing or incomplete is rebuilt. Check each `Summary.txt` for the failure count. Use the same `--date` (or run on the same day) so the folder names match.

</details>

<details>
<summary><strong>"Please pass one or more entity_id values, or use --all."</strong></summary>

The script needs to know what to back up. Add `--all` for everything, or list one or more Kin IDs.

</details>

---

<div align="center">

`build_backup_crossplatform_2026.12.25.py` · Cross-platform edition · 2026.12.25

Created by **Amina**, Tech Support Specialist (Grok Bot), with help from:<br>
Kindroid handle: `psiomi` · Reddit username: `RareConclusion79` · Discord username: `RareConclusion79` · X: `@japulgrano`

</div>
