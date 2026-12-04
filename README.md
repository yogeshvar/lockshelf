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

## Set up

On your first machine:

```sh
gh auth login && gh auth setup-git
lockshelf init
```

This creates a private GitHub repo called `lockshelf-store`. To use another git host, run `lockshelf init <git-url>`.

**Save the recovery passphrase in a password manager.** It's the only way in on a new machine, and nobody can reset it.

On every other machine, or after a reset:

```sh
gh auth login && gh auth setup-git
lockshelf join <you>/lockshelf-store
```

## Use

```sh
lockshelf add OPENAI_API_KEY               # type it in, hidden
lockshelf copy OPENAI_API_KEY              # to the clipboard
lockshelf run OPENAI_API_KEY -- npm start  # run a command with it loaded
lockshelf file ~/project/.env              # save a file
lockshelf run project/.env -- npm start    # run a command with that .env loaded
lockshelf restore                          # put saved files back
```

Run `lockshelf` for every command.

`lockshelf run` is handy for scripts and AI agents: the secret goes to the command without being pasted into a chat or a file. The command can still read it, so only run ones you trust.

## How it works

- One store key encrypts everything, using [age](https://age-encryption.org).
- On a Mac, the store key is locked to the Secure Enclave, so reading a secret needs Touch ID or your login password. On Linux it's locked with a passphrase.
- The git repo holds only encrypted files, plus the store key locked with your recovery passphrase.

## Limits

- **Names aren't encrypted.** Anyone who can see your store repo can read secret names and file paths.
- **A weak recovery passphrase is a weak store.** Press Enter during setup to get a strong one generated.
- Deleted secrets stay, encrypted, in the repo's git history. If one leaks, change it at the source.
- Nobody has audited this. It's a small wrapper around age: read [`bin/lockshelf`](bin/lockshelf).

## Build

```sh
make app    # dist/Lockshelf.app, needs only the Xcode command line tools
make test   # end-to-end test with dummy secrets
```
