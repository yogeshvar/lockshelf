// swift-tools-version:5.9
import PackageDescription

let package = Package(
    name: "Lockshelf",
    platforms: [.macOS(.v14)],
    targets: [
        .executableTarget(
            name: "Lockshelf",
            path: "Sources/Lockshelf"
        )
    ]
)
