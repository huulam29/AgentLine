import Foundation
import XCTest

@testable import AgentlineCore

final class SecretsFileTests: XCTestCase {
    func testKeychainMigrationCopiesIntoTheFileAndKeychainWins() throws {
        let dir = FileManager.default.temporaryDirectory.appending(path: "secrets-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = SecretsFile(home: dir)
        try file.set("old-file-value", for: "OPENROUTER_API_KEY")
        try file.set("keep-me", for: "JIRA_EMAIL")
        let copied = try KeyMigration.merge(
            ["OPENROUTER_API_KEY": "from-keychain", "TELEGRAM_BOT_TOKEN": "tg-1", "bad name": "x", "EMPTY_KEY": ""],
            into: file)
        XCTAssertEqual(copied, ["OPENROUTER_API_KEY", "TELEGRAM_BOT_TOKEN"])
        XCTAssertEqual(
            file.read(),
            ["OPENROUTER_API_KEY": "from-keychain", "TELEGRAM_BOT_TOKEN": "tg-1", "JIRA_EMAIL": "keep-me"])
        // running it again changes nothing
        XCTAssertEqual(try KeyMigration.merge(["TELEGRAM_BOT_TOKEN": "tg-1"], into: file), [])
    }

    private func scratchHome() -> URL {
        FileManager.default.temporaryDirectory.appending(path: "home-\(UUID().uuidString)", directoryHint: .isDirectory)
    }

    private func touch(_ name: String, in home: URL) throws {
        try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true)
        try Data().write(to: home.appending(path: name))
    }

    func testAFreshDataFolderNeverReadsTheKeychain() throws {
        let home = scratchHome()
        defer { try? FileManager.default.removeItem(at: home) }
        // the folder doesn't exist yet
        XCTAssertFalse(KeyMigration.shouldRun(home: home, alreadyDone: false))
        // it exists, with only what the app writes before the engine starts
        try touch("running.marker", in: home)
        try touch("app.lock", in: home)
        XCTAssertFalse(KeyMigration.shouldRun(home: home, alreadyDone: false))
    }

    func testAFolderStartedFreshIsNotMigratedOnALaterLaunch() throws {
        let home = scratchHome()
        defer { try? FileManager.default.removeItem(at: home) }
        // first launch: nothing there, so no Keychain read; the caller sets the flag anyway
        XCTAssertFalse(KeyMigration.shouldRun(home: home, alreadyDone: false))
        // the engine then made its settings and ledger; the second launch sees the flag
        try touch("agentline.toml", in: home)
        try touch("agentline.db", in: home)
        XCTAssertFalse(KeyMigration.shouldRun(home: home, alreadyDone: true))
    }

    func testAnOldInstallIsMigratedOnce() throws {
        for earlier in ["agentline.toml", "agentline.db"] {
            let home = scratchHome()
            defer { try? FileManager.default.removeItem(at: home) }
            try touch(earlier, in: home)
            XCTAssertTrue(KeyMigration.hasPreSecretsFileInstall(home: home), earlier)
            XCTAssertTrue(KeyMigration.shouldRun(home: home, alreadyDone: false), earlier)
            XCTAssertFalse(KeyMigration.shouldRun(home: home, alreadyDone: true), earlier)
        }
    }

    func testAFolderWithASecretsFileIsNotMigrated() throws {
        let home = scratchHome()
        defer { try? FileManager.default.removeItem(at: home) }
        try touch("agentline.toml", in: home)
        try touch("agentline.db", in: home)
        try SecretsFile(home: home).set("sk-1", for: "OPENROUTER_API_KEY")
        XCTAssertFalse(KeyMigration.shouldRun(home: home, alreadyDone: false))
    }

    func testRoundTripPermissionsAndEngineFormat() throws {
        let dir = FileManager.default.temporaryDirectory.appending(path: "secrets-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: dir) }
        let file = SecretsFile(home: dir)
        try file.set("sk-or-abc123", for: "OPENROUTER_API_KEY")
        try file.set("tok-2", for: "JIRA_API_TOKEN")
        XCTAssertEqual(file.read(), ["OPENROUTER_API_KEY": "sk-or-abc123", "JIRA_API_TOKEN": "tok-2"])
        let mode = try FileManager.default.attributesOfItem(atPath: file.url.path)[.posixPermissions] as? Int
        XCTAssertEqual(mode, 0o600)
        // the same NAME=value format the engine's agentline.secrets reads
        let text = try String(contentsOf: file.url, encoding: .utf8)
        XCTAssertTrue(text.contains("OPENROUTER_API_KEY=sk-or-abc123\n"))
        XCTAssertTrue(try file.delete("JIRA_API_TOKEN"))
        XCTAssertFalse(try file.delete("JIRA_API_TOKEN"))
        XCTAssertEqual(file.names(), ["OPENROUTER_API_KEY"])
        XCTAssertThrowsError(try file.set("x", for: "bad name"))
        XCTAssertThrowsError(try file.set("two\nlines", for: "GOOD_NAME"))
    }
}
