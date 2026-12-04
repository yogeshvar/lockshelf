import AppKit

/// Talks to the bundled `lockshelf` command, which does all the encryption.
final class Shelf: ObservableObject {
    @Published var names: [String] = []
    @Published var isSetUp = true
    @Published var status = ""
    @Published var busy = false

    // View state lives here because SwiftUI's @State needs Xcode to build, and this only needs the command line tools.
    @Published var search = ""
    @Published var selected = 0
    @Published var adding = false
    @Published var newName = ""
    @Published var newValue = ""
    @Published var atLogin = LoginItem.isEnabled

    var clipboardSeconds = 45.0
    var board = NSPasteboard.general
    private let cli = Bundle.main.url(forResource: "lockshelf", withExtension: nil)!

    private struct Result { let ok: Bool; let out: Data; let error: String }

    /// Runs the command off the main thread and calls back on it.
    private func run(_ args: [String], input: String = "", then: @escaping (Result) -> Void) {
        let p = Process(), out = Pipe(), err = Pipe(), stdin = Pipe()
        // Through python3, because macOS blocks direct runs of a downloaded, un-notarized script.
        p.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        p.arguments = ["python3", cli.path] + args
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + (env["PATH"] ?? "/usr/bin:/bin")
        env["GIT_TERMINAL_PROMPT"] = "0"
        p.environment = env
        p.standardInput = stdin; p.standardOutput = out; p.standardError = err
        DispatchQueue.global(qos: .userInitiated).async {
            var result = Result(ok: false, out: Data(), error: "Couldn't start the lockshelf command")
            if (try? p.run()) != nil {
                try? stdin.fileHandleForWriting.write(contentsOf: Data(input.utf8))
                try? stdin.fileHandleForWriting.close()
                let data = out.fileHandleForReading.readDataToEndOfFile()
                let message = String(decoding: err.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                p.waitUntilExit()
                let last = message.split(separator: "\n").last.map(String.init) ?? ""
                result = Result(ok: p.terminationStatus == 0, out: data,
                                error: last.replacingOccurrences(of: "lockshelf: ", with: ""))
            }
            DispatchQueue.main.async { then(result) }
        }
    }

    func refresh() {
        run(["ls"]) { r in
            self.isSetUp = r.ok
            self.names = String(decoding: r.out, as: UTF8.self).split(separator: "\n").map(String.init)
        }
    }

    func copy(_ name: String) {
        status = "Unlocking…"; busy = true
        run(["get", name]) { r in
            self.busy = false
            guard r.ok, let text = String(data: r.out, encoding: .utf8) else {
                self.status = r.ok ? "\(name) isn't text" : "Not copied: \(r.error)"
                return
            }
            let board = self.board
            board.clearContents()
            board.setString(text, forType: .string)
            // Asks clipboard managers not to keep it.
            board.setString("", forType: NSPasteboard.PasteboardType("org.nspasteboard.ConcealedType"))
            let mine = board.changeCount
            self.status = "Copied \(name). Clears in \(Int(self.clipboardSeconds)) seconds"
            DispatchQueue.main.asyncAfter(deadline: .now() + self.clipboardSeconds) {
                if board.changeCount == mine { board.clearContents(); self.status = "Clipboard cleared" }
            }
        }
    }

    func add(_ name: String, _ value: String, done: @escaping (Bool) -> Void) {
        status = "Saving…"; busy = true
        run(["add", name], input: value) { r in
            self.busy = false
            self.status = !r.ok ? "Not saved: \(r.error)" : r.error.isEmpty ? "Saved \(name)" : r.error
            self.refresh()
            done(r.ok)
        }
    }

    func sync() {
        status = "Syncing…"; busy = true
        run(["sync"]) { r in
            self.busy = false
            self.status = r.ok ? "Synced" : r.error
            self.refresh()
        }
    }

    /// Setup asks for the recovery passphrase, so it happens in Terminal and never in this app.
    func openSetup(joining: Bool) {
        let tool = "python3 '" + cli.path.replacingOccurrences(of: "'", with: "'\\''") + "'"
        let step = joining
            ? "printf 'Your store (owner/repo): '; read -r repo; \(tool) join \"$repo\""
            : "\(tool) init"
        let script = "#!/bin/sh\nexport PATH=\"/opt/homebrew/bin:/usr/local/bin:$PATH\"\nclear\n\(step)\n"
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("Lockshelf setup.command")
        do {
            try script.write(to: file, atomically: true, encoding: .utf8)
            try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: file.path)
            NSWorkspace.shared.open(file)
        } catch { status = "Run this in a terminal: lockshelf \(joining ? "join" : "init")" }
    }
}

/// A LaunchAgent rather than SMAppService, which is unreliable for apps without a Developer ID.
enum LoginItem {
    private static let label = "io.github.yogeshvar.Lockshelf"
    private static let file = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("Library/LaunchAgents/\(label).plist")

    static var isEnabled: Bool { FileManager.default.fileExists(atPath: file.path) }

    static func set(_ on: Bool) {
        guard on, let exe = Bundle.main.executablePath else { try? FileManager.default.removeItem(at: file); return }
        let plist: [String: Any] = ["Label": label, "ProgramArguments": [exe], "RunAtLoad": true]
        try? FileManager.default.createDirectory(at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        try? PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0).write(to: file)
    }
}
