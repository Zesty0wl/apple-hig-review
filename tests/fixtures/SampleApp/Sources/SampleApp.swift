import SwiftUI

// A deliberately imperfect app for testing apple-hig-review. Each problem is
// one the reviewers should find; see tests/fixtures/SampleApp/EXPECTED.md.

@main
struct SampleApp: App {
    var body: some Scene {
        WindowGroup {
            TabView {
                NavigationStack { HomeScreen() }
                    .tabItem { Label("Home", systemImage: "house") }
                NavigationStack { SettingsScreen() }
                    .tabItem { Label("Settings", systemImage: "gear") }
            }
            .preferredColorScheme(.dark)
        }
    }
}

struct HomeScreen: View {
    @State private var items = ["Alpha", "Bravo", "Charlie"]
    @State private var pulse = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Circle().fill(Color.red).frame(width: 8, height: 8)
                        .scaleEffect(pulse ? 1.6 : 1)
                        .onAppear {
                            withAnimation(.easeInOut(duration: 1).repeatForever()) { pulse = true }
                        }
                    Text("LIVE").font(.system(size: 9, weight: .bold))
                }
                ForEach(items, id: \.self) { item in
                    HStack {
                        Text(item).font(.custom("Avenir-Heavy", size: 15)).lineLimit(1)
                        Spacer()
                        Button { items.removeAll { $0 == item } } label: {
                            Image(systemName: "trash")
                        }
                        .frame(width: 28, height: 28)
                    }
                    .padding()
                    .background(Color(red: 0.1, green: 0.1, blue: 0.12))
                    .foregroundStyle(Color(hex: "#5a5a5a"))
                }
                Text("Tap to refresh").onTapGesture { Task { try? await Store.shared.refresh() } }
            }
            .padding()
        }
        .navigationTitle("Home")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            Button { } label: { Image(systemName: "bell") }
        }
    }
}

struct SettingsScreen: View {
    @State private var name = ""

    var body: some View {
        Form {
            TextField("Your name", text: $name)
            Button("Delete account", role: .destructive) {
                Task { try? await Store.shared.deleteAccount() }
            }
        }
        .navigationTitle("Settings")
    }
}

final class Store {
    static let shared = Store()
    func refresh() async throws {}
    func deleteAccount() async throws {}
}

extension Color {
    init(hex: String) {
        var v: UInt64 = 0
        Scanner(string: hex.trimmingCharacters(in: CharacterSet(charactersIn: "#"))).scanHexInt64(&v)
        self.init(red: Double((v >> 16) & 0xff) / 255, green: Double((v >> 8) & 0xff) / 255, blue: Double(v & 0xff) / 255)
    }
}
