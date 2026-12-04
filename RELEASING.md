# Releasing Lockshelf

1. Bump `CFBundleShortVersionString` and `CFBundleVersion` in `Resources/Info.plist`.
2. `make test && make release`. This writes `release/Lockshelf-<version>.zip` and prints its SHA-256.
3. `gh release create vX.Y.Z release/Lockshelf-X.Y.Z.zip --title "Lockshelf X.Y.Z" --notes "..."`
4. In `yogeshvar/homebrew-tap`, set `version` and `sha256` in `Casks/lockshelf.rb`, and `url` and `sha256` in `Formula/lockshelf-cli.rb` (the source tarball of the tag), then run `brew style --cask yogeshvar/tap/lockshelf`.

The app is ad-hoc signed and not notarized, because there is no Apple Developer ID.
