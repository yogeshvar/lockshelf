import SwiftUI

@main
struct LockshelfApp: App {
    @StateObject private var shelf = Shelf()

    var body: some Scene {
        MenuBarExtra("Lockshelf", systemImage: "lock.rectangle.stack") {
            ShelfView(shelf: shelf)
        }
        .menuBarExtraStyle(.window)
    }
}
