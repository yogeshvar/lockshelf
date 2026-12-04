APP_NAME = Lockshelf
VERSION := $(shell /usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" Resources/Info.plist)
APP_BUNDLE = dist/$(APP_NAME).app
ZIP = release/$(APP_NAME)-$(VERSION).zip
PREFIX ?= $(HOME)/.local
# Universal (Apple Silicon + Intel) for releases; native arch for quick local builds.
RELEASE_FLAGS = -c release --arch arm64 --arch x86_64

.PHONY: build app run test install uninstall release icon clean

build:
	swift build -c release

# Bundle the binary at $(1) into dist/Lockshelf.app and ad-hoc sign it.
define bundle
	rm -rf dist
	mkdir -p $(APP_BUNDLE)/Contents/MacOS $(APP_BUNDLE)/Contents/Resources
	cp $(1) $(APP_BUNDLE)/Contents/MacOS/$(APP_NAME)
	cp Resources/Info.plist $(APP_BUNDLE)/Contents/
	cp Resources/AppIcon.icns $(APP_BUNDLE)/Contents/Resources/
	cp bin/lockshelf $(APP_BUNDLE)/Contents/Resources/lockshelf
	codesign --force --sign - --timestamp=none $(APP_BUNDLE)
endef

app: build
	$(call bundle,.build/release/$(APP_NAME))
	@echo "Built $(APP_BUNDLE) ($(VERSION))"

run: app
	open $(APP_BUNDLE)

# Dummy secrets in a throwaway home folder; also runs on Linux.
test:
	python3 -B -m unittest discover -s tests -v

install:
	mkdir -p $(PREFIX)/bin
	ln -sf $(abspath bin/lockshelf) $(PREFIX)/bin/lockshelf
	@echo "Installed $(PREFIX)/bin/lockshelf -> bin/lockshelf"

uninstall:
	rm -f $(PREFIX)/bin/lockshelf

# The GitHub release asset: a universal, ad-hoc signed Lockshelf.app in a zip.
release:
	swift build $(RELEASE_FLAGS)
	$(call bundle,$$(swift build $(RELEASE_FLAGS) --show-bin-path)/$(APP_NAME))
	codesign --verify --deep --strict $(APP_BUNDLE)
	lipo -archs $(APP_BUNDLE)/Contents/MacOS/$(APP_NAME)
	mkdir -p release
	rm -f $(ZIP)
	ditto -c -k --sequesterRsrc --keepParent $(APP_BUNDLE) $(ZIP)
	@echo "$(ZIP)  $$(du -h $(ZIP) | cut -f1)"
	@shasum -a 256 $(ZIP)

# Regenerate Resources/AppIcon.icns from scripts/make-icon.swift.
icon:
	rm -rf .build/icon && mkdir -p .build/icon/AppIcon.iconset
	swift scripts/make-icon.swift .build/icon/icon.png
	for s in 16 32 128 256 512; do \
	  sips -z $$s $$s .build/icon/icon.png --out .build/icon/AppIcon.iconset/icon_$${s}x$${s}.png >/dev/null; \
	  sips -z $$((s*2)) $$((s*2)) .build/icon/icon.png --out .build/icon/AppIcon.iconset/icon_$${s}x$${s}@2x.png >/dev/null; \
	done
	iconutil -c icns .build/icon/AppIcon.iconset -o Resources/AppIcon.icns

clean:
	rm -rf .build dist release
