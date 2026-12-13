import Foundation

@main enum TouchLayoutLibraryCheck {
    static func main() throws {
        let settings = try JSONDecoder().decode(SettingsFile.self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))).settings
        let suite = "BOTWTouchLibraryTest." + UUID().uuidString
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        var checks = 0
        func check(_ condition: @autoclosure () -> Bool, _ message: String) {
            checks += 1
            if !condition() { fatalError("FAIL: " + message) }
            print("PASS: " + message)
        }
        let model = LauncherModel(settings, defaults: defaults, preferredLanguages: ["en-US"])
        check(model.touchLayouts.count == 1, "a fresh library starts with one selected layout")
        let original = model.selectedTouchLayoutID
        let key = "DM_BOTW_PAD_A_X_PT"
        model.values[key] = "20"
        model.addTouchLayout(name: "  Copy  ", copyCurrent: true)
        check(model.touchLayouts.count == 2 && model.touchLayouts.last?.name == "Copy", "copy adds a named layout and trims its name")
        check(model.values[key] == "20", "copy retains the edited A-button position")
        let copied = model.selectedTouchLayoutID
        model.renameTouchLayout("Custom")
        check(model.touchLayouts.last?.name == "Custom", "rename keeps the copied layout and its values")
        model.addTouchLayout(name: "Default", copyCurrent: false)
        check(model.values[key] != "20", "a new default layout uses the tested defaults")
        model.selectTouchLayout(copied)
        check(model.values[key] == "20", "selecting the copy restores its independent button position")
        model.apply()
        let reopened = LauncherModel(settings, defaults: defaults, preferredLanguages: ["en-US"])
        check(reopened.touchLayouts.count == 3 && reopened.selectedTouchLayoutID == copied && reopened.values[key] == "20", "library entries, selection and positions survive reopening")
        let single = try JSONDecoder().decode(BotwTouchLayoutsFile.self, from: model.exportTouchLayouts(all: false))
        check(single.layouts.count == 1 && single.layouts[0].name == "Custom", "selected-layout export contains only the selected entry")
        let data = try model.exportTouchLayouts(all: true)
        let all = try JSONDecoder().decode(BotwTouchLayoutsFile.self, from: data)
        check(all.layouts.count == 3 && all.game == "01007EF00011E000", "library export contains every entry and identifies BOTW")
        try model.importTouchLayouts(data, normalArea: .normal, compactArea: .compact)
        check(model.touchLayouts.count == 6 && model.touchLayouts.last?.name == "Default (2)" && model.selectedTouchLayoutID == copied, "JSON import adds every exported entry, gives duplicate names a suffix and preserves the selection")
        let before = model.touchLayouts.map(\.id)
        do { try model.importTouchLayouts(Data("invalid JSON".utf8), normalArea: .normal, compactArea: .compact); fatalError("invalid import accepted") }
        catch { check(model.touchLayouts.map(\.id) == before, "invalid JSON leaves every existing layout unchanged") }
        var object = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        object["schemaVersion"] = 999
        do { try model.importTouchLayouts(JSONSerialization.data(withJSONObject: object), normalArea: .normal, compactArea: .compact); fatalError("unknown version accepted") }
        catch { check(model.touchLayouts.map(\.id) == before, "an unsupported file version leaves the library unchanged") }
        model.addTouchLayout(name: "   ", copyCurrent: true)
        check(model.touchLayouts.map(\.id) == before, "a blank layout name cannot add an entry")
        model.deleteTouchLayout(copied)
        check(!model.touchLayouts.contains { $0.id == copied } && model.touchLayouts.contains { $0.id == original }, "deleting a copy preserves the original layout")
        for id in model.touchLayouts.map(\.id) { model.deleteTouchLayout(id) }
        check(model.touchLayouts.count == 1, "deleting entries always preserves one usable layout")
        print("Touch layout library: \(checks) checks passed")
    }
}
