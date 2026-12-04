import SwiftUI

struct ShelfView: View {
    @ObservedObject var shelf: Shelf
    @FocusState private var searching: Bool

    private var matches: [String] {
        shelf.search.isEmpty ? shelf.names : shelf.names.filter { $0.localizedCaseInsensitiveContains(shelf.search) }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if !shelf.isSetUp { setup } else if shelf.adding { addForm } else { list }
            if !shelf.status.isEmpty {
                Text(shelf.status).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
            Divider()
            footer
        }
        .padding(12)
        .frame(width: 320)
        .onAppear { shelf.refresh(); searching = true }
        .onReceive(NotificationCenter.default.publisher(for: NSWindow.didBecomeKeyNotification)) { _ in
            shelf.refresh()
        }
    }

    private var setup: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Set up Lockshelf").font(.headline)
            Text("This opens Terminal and gives you a recovery passphrase. Save it in a password manager: it's the only way back in if you lose this Mac.")
                .font(.callout).fixedSize(horizontal: false, vertical: true)
            Button("Create a new store") { shelf.openSetup(joining: false) }.buttonStyle(.borderedProminent)
            Button("Use my existing store") { shelf.openSetup(joining: true) }
        }
    }

    private var list: some View {
        VStack(alignment: .leading, spacing: 8) {
            TextField("Search secrets", text: $shelf.search)
                .textFieldStyle(.roundedBorder)
                .focused($searching)
                .onChange(of: shelf.search) { shelf.selected = 0 }
                .onSubmit { if matches.indices.contains(shelf.selected) { shelf.copy(matches[shelf.selected]) } }
                .onKeyPress(.downArrow) { shelf.selected = min(shelf.selected + 1, max(matches.count - 1, 0)); return .handled }
                .onKeyPress(.upArrow) { shelf.selected = max(shelf.selected - 1, 0); return .handled }
            if matches.isEmpty {
                Text(shelf.names.isEmpty ? "Nothing saved yet" : "No matches").foregroundStyle(.secondary)
            }
            ScrollViewReader { scroll in
                ScrollView {
                    LazyVStack(spacing: 2) {
                        ForEach(Array(matches.enumerated()), id: \.element) { i, item in row(item, i == shelf.selected) }
                    }
                }
                .frame(height: min(CGFloat(matches.count) * 30, 300))
                .onChange(of: shelf.selected) { if matches.indices.contains(shelf.selected) { scroll.scrollTo(matches[shelf.selected]) } }
            }
        }
        .disabled(shelf.busy)
    }

    private func row(_ item: String, _ isSelected: Bool) -> some View {
        Button { shelf.copy(item) } label: {
            HStack {
                Image(systemName: item.contains("/") || item.hasPrefix(".") ? "doc.text" : "key")
                    .frame(width: 18).foregroundStyle(.secondary)
                Text(item).lineLimit(1).truncationMode(.middle)
                Spacer(minLength: 0)
            }
            .padding(.horizontal, 6).frame(height: 28)
            .background(isSelected ? Color.accentColor.opacity(0.2) : .clear, in: RoundedRectangle(cornerRadius: 6))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help("Copy \(item)")
    }

    private var addForm: some View {
        VStack(alignment: .leading, spacing: 8) {
            TextField("Name, like OPENAI_API_KEY", text: $shelf.newName).textFieldStyle(.roundedBorder)
            SecureField("Secret", text: $shelf.newValue).textFieldStyle(.roundedBorder).onSubmit(save)
            HStack {
                Button("Save", action: save).buttonStyle(.borderedProminent)
                    .disabled(shelf.newName.isEmpty || shelf.newValue.isEmpty || shelf.busy)
                Button("Cancel") { closeForm() }.keyboardShortcut(.cancelAction)
            }
        }
    }

    private var footer: some View {
        HStack(spacing: 12) {
            if shelf.isSetUp {
                Button { shelf.adding = true } label: { Image(systemName: "plus") }.help("Add a secret").keyboardShortcut("n")
                Button { shelf.sync() } label: { Image(systemName: "arrow.triangle.2.circlepath") }
                    .help("Sync").keyboardShortcut("r").disabled(shelf.busy)
            }
            Toggle("Open at login", isOn: $shelf.atLogin).toggleStyle(.checkbox).font(.caption)
                .onChange(of: shelf.atLogin) { LoginItem.set(shelf.atLogin) }
            Spacer()
            Button("Quit") { NSApp.terminate(nil) }.keyboardShortcut("q")
        }
        .buttonStyle(.borderless)
    }

    private func save() {
        guard !shelf.newName.isEmpty, !shelf.newValue.isEmpty else { return }
        shelf.add(shelf.newName, shelf.newValue) { if $0 { closeForm() } }
    }

    private func closeForm() { shelf.adding = false; shelf.newName = ""; shelf.newValue = "" }
}
