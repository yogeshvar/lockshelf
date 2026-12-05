<p align="center"><img src="docs/icon.png" width="128" alt="Lockshelf icon"></p>

# Lockshelf

**Your API keys, passwords and `.env` files, encrypted on your own machine.** Unlock them with Touch ID on a Mac or a passphrase on Linux, and sync them through your own private git repo. Free, MIT licensed, no account and no server.

<p align="center"><img src="docs/window.png" width="320" alt="The Lockshelf menu bar window with a search box and three saved secrets"></p>

## Install

**Mac** (menu bar app and `lockshelf` command, macOS 14 or later):

```sh
brew install --cask yogeshvar/tap/lockshelf
```

The app isn't notarized by Apple, so macOS blocks the first launch. Open it once, then go to System Settings → Privacy & Security and click **Open Anyway**.

**Linux** (command only), with [Homebrew](https://brew.sh):

```sh
brew install yogeshvar/tap/lockshelf-cli gh
```

Or without it: install [`age`](https://github.com/FiloSottile/age/releases) 1.3 or newer, `git`, `python3` and [`gh`](https://cli.github.com), then:

```sh
mkdir -p ~/.local/bin
curl -fsSL https://raw.githubusercontent.com/yogeshvar/lockshelf/main/bin/lockshelf -o ~/.local/bin/lockshelf
chmod +x ~/.local/bin/lockshelf
```

From a checkout of this repo, `make install` symlinks `bin/lockshelf` into `~/.local/bin`. `PREFIX` overrides `~/.local`.

The command needs `age` 1.3 or newer, `git` and `python3` on your `PATH`. A Mac also needs `age-plugin-se`, because the store key is locked to the Secure Enclave. The menu bar app runs its bundled copy of the command through `python3`, because macOS blocks a direct run of that downloaded, un-notarized script. It looks for tools in `/opt/homebrew/bin` and `/usr/local/bin` as well as your `PATH`. `gh` is for the default GitHub setup below. Any git remote works, and so does no remote at all.

On Linux, `lockshelf copy` needs `wl-copy` (from wl-clipboard) or `xclip`.

## Set up

On your first machine:

```sh
gh auth login && gh auth setup-git
lockshelf init
```

This creates a private GitHub repo called `lockshelf-store`. To use another git host, create an empty repo and run `lockshelf init <git-url>`. That URL is added as `origin`. If `gh` is missing or can't create the repo, the store still exists on this machine. Add a remote later:

```sh
git -C ~/.local/share/lockshelf remote add origin <git-url>
lockshelf sync
```

`init` asks for a recovery passphrase. Press Enter to get a strong one generated, then type it once more so Lockshelf can check you saved it. **Save the recovery passphrase in a password manager.** It's the only way in on a new machine, and nobody can reset it.

On a Mac the store key is then locked to the Secure Enclave (Touch ID or your login password). On Linux it's locked with a passphrase for this machine, which you type each time you read a secret. That one is separate from the recovery passphrase.

`init` refuses to run if `~/.local/share/lockshelf` or `~/.config/lockshelf/key.age` already exists.

On every other machine, or after a reset:

```sh
gh auth login && gh auth setup-git
lockshelf join <you>/lockshelf-store
```

`join` takes `owner/repo` (cloned with `gh repo clone` when `gh` is installed) or any git URL (cloned with `git`). It asks for the recovery passphrase, then locks the store key to that machine the same way `init` does. If `~/.local/share/lockshelf` is already there, it skips the clone and locks that copy to this machine. It refuses to run when this machine already has a key.

## Menu bar

On a Mac the app is a menu bar item (no Dock icon). The window lists every saved name. The search box is focused when the window opens. Arrow keys move the selection; Return or a click copies that row. A key icon is a secret. A document icon is a saved file (the name contains `/` or starts with `.`). The list refreshes when the window opens and when it becomes active again. An empty store says "Nothing saved yet". A search with no hits says "No matches".

Copying unlocks the store, then puts the text on the clipboard, marked concealed so clipboard managers can leave it out. The app clears that clipboard after 45 seconds if nothing else was copied in the meantime. Only text can be copied from the window. **+** (⌘N) opens a name field and a secret field; Save runs `lockshelf add`. **Sync** (⌘R) runs `lockshelf sync`. **Open at login** writes `~/Library/LaunchAgents/io.github.yogeshvar.Lockshelf.plist`, a LaunchAgent that opens the app at login; turning it off deletes that file. **Quit** is ⌘Q.

Until this Mac has a store, the window offers two buttons, and both open Terminal. The recovery passphrase is typed there, never in the app. **Create a new store** runs `lockshelf init`. **Use my existing store** asks for `owner/repo`, then runs `lockshelf join`. Deleting a secret and putting files back are commands, not buttons.

## Use

```sh
lockshelf add OPENAI_API_KEY               # type it in, hidden
lockshelf copy OPENAI_API_KEY              # to the clipboard
lockshelf run OPENAI_API_KEY -- npm start  # run a command with it loaded
lockshelf file ~/project/.env              # save a file
lockshelf run project/.env -- npm start    # run a command with that .env loaded
lockshelf restore                          # put saved files back
```

Run `lockshelf` for every command. `lockshelf help`, `-h` and `--help` print the same list.

`lockshelf run` is handy for scripts and AI agents: the secret goes to the command without being pasted into a chat or a file. The command can still read it, so only run ones you trust.

### Commands

`lockshelf init [git-url]`
First machine. See [Set up](#set-up). When the push works it prints `Ready and synced`.

`lockshelf join <owner/repo|git-url>`
Another or freshly reset machine. See [Set up](#set-up). A wrong recovery passphrase stops there; run `join` again.

`lockshelf add NAME`
Save one secret. You type the value with no echo, or pipe it (`printf '%s' 'secret' | lockshelf add NAME`). The value is never an argument. A piped value loses trailing newlines. An empty value is refused. Names use letters, digits, `_`, `.` and `-`, and start with a letter, digit or `_`. Syncs after saving.

`lockshelf file PATH...`
Save files or folders. Each path has to live under your home folder, and it is stored as that path (`project/.env`, not the absolute path). Empty files and anything that isn't a regular file are skipped. A folder is walked, and entries named `node_modules`, `agent`, `cache`, `.DS_Store` or `known_hosts.old` are skipped. The executable bit is kept. Syncs, then prints `Saved N files`.

`lockshelf ls [text]`
List secret names and saved paths, sorted. No unlock. With an argument, only names that contain it (case ignored; only the first argument counts).

`lockshelf get NAME`
Print a secret or a saved file. `NAME` is the secret, the path as `ls` shows it, or an absolute path or `~/` path to that file. On a terminal, a value with no trailing newline gets one. Piped output is the raw bytes.

`lockshelf copy NAME`
Copy it to the clipboard and print `Copied <name>`. On a Mac the paste is marked concealed (`org.nspasteboard.ConcealedType`). On Linux this needs `wl-copy` or `xclip`. This command leaves the clipboard alone afterwards. The 45 second clear is the menu bar app.

`lockshelf run NAME... -- COMMAND...`
Run `COMMAND` in place of this process, with those secrets in the environment. A secret becomes one variable, and any character outside letters, digits and `_` in the name becomes `_` (`my.key` is `my_key`). A saved file is always parsed as a `.env`, whatever its name: optional `export`, single or double quotes, and `#` comments on unquoted values. Later names override earlier ones. Variables already in the environment stay.

`lockshelf restore [--force] [PREFIX...]`
Write saved files back under your home folder. A file that is already there is kept unless you pass `--force`. A prefix limits which paths: `lockshelf restore project` restores `project/.env` and `project/tool`, and `lockshelf restore project/.env` restores that file. Restored files are `0600`, or `0700` when the saved file was executable. Each line says `kept` or `restored`. This does not sync.

`lockshelf rm NAME`
Delete a secret or a saved file, then sync. Prints `Deleted <name>`. The ciphertext stays in the repo's git history.

`lockshelf sync`
Commit local changes (message `update`, and only if something changed), pull `--rebase` from `origin` `main`, and push. `add`, `file` and `rm` do this themselves; they still exit successfully when the change is saved but the push does not. `sync` itself exits 1 in that case.

With no `origin`, everything stays on this machine and `sync` exits 1. If the remote can't be reached, the change is saved here; run `lockshelf sync` again later. If the pull fails (the same secret changed on two machines), Lockshelf aborts the rebase and tells you to resolve it with git in `~/.local/share/lockshelf`.

## How it works

- One store key encrypts everything, using [age](https://age-encryption.org).
- On a Mac, the store key is locked to the Secure Enclave, so reading a secret needs Touch ID or your login password. Where the Mac supports it, that enclave key is post-quantum; otherwise Lockshelf falls back to a classic one. On Linux the store key is locked with a passphrase you type on every read. That machine passphrase is separate from the recovery passphrase.
- The git repo holds only encrypted files, plus the store key locked with your recovery passphrase (`recovery.age`). The config directory and the store directory are private to your user.
- This machine's lock is `~/.config/lockshelf` (override with `LOCKSHELF_CONF`) and is never synced. `key.age` is the store key locked to this machine, `enclave.txt` is the Secure Enclave identity on a Mac, and `store.pub` is the recipient new secrets are encrypted to. `store.pub` stays local so a tampered repo can't swap the key.
- The repo is `~/.local/share/lockshelf` (override with `LOCKSHELF_STORE`), on branch `main`. Secrets are `values/<name>.age`. Files are `files/<path-under-home>.age`. Commits use a fixed identity, `lockshelf` / `lockshelf@localhost`, so this works on a machine with no git config, and signing is turned off for them.

## Limits

- **Names aren't encrypted.** Anyone who can see your store repo can read secret names and file paths.
- **A weak recovery passphrase is a weak store.** Press Enter during setup to get a strong one generated.
- Deleted secrets stay, encrypted, in the repo's git history. If one leaks, change it at the source.
- Nobody has audited this. It's a small wrapper around age: read [`bin/lockshelf`](bin/lockshelf).

## Build

Needs the Xcode command line tools (`swift`). `make app` needs nothing else.

```sh
make build       # swift build -c release
make app         # dist/Lockshelf.app, ad-hoc signed, with bin/lockshelf inside
make run         # build the app and open it
make test        # end-to-end test with dummy secrets
make install     # symlink bin/lockshelf to ~/.local/bin/lockshelf
make uninstall   # remove that symlink
make release     # universal (Apple silicon and Intel) zip at release/Lockshelf-<version>.zip; prints its size and SHA-256
make icon        # rebuild Resources/AppIcon.icns from scripts/make-icon.swift
make clean       # remove .build, dist and release
```

`PREFIX` overrides `~/.local` for `install` and `uninstall`. The version in the zip name is `CFBundleShortVersionString` in `Resources/Info.plist`. `make release` checks the ad-hoc signature. The app is not notarized.

## Running the tests

```sh
make test
```

That runs `python3 -B -m unittest discover -s tests -v` from the repo. Run that command yourself if you want the same thing without `make`.

The test is end to end: dummy secrets in a throwaway home folder, and a local bare git repo as the remote. It does not read your store, and it does not use the network. It needs `python3`, `git` and `age`. On a Mac it also needs `age-plugin-se`. There the test makes its own Secure Enclave key with no Touch ID prompt. The same test runs on Linux, where it answers the passphrase prompts on a terminal.

It drives two machines through `init`, `add` (including a name that must be rejected), `file` on a folder, `run` with a secret and a `.env`, `join` (wrong passphrase, then the right one), `get`, `restore` (a file that already exists is kept, and an executable stays executable), `rm`, `sync` and `ls`. It also checks the store files do not contain the plaintext secret.
