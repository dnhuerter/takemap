import Foundation

/// The project folders pinned in the sister app Papercut. Only read, and only listed: both apps work without the other.
struct PapercutProjects {
    let folders: [(path: String, title: String)]

    /// Papercut keeps its data in the folder it was built from, which its Info.plist names.
    init(app: URL) throws {
        var state = Data("{}".utf8)  // Papercut was never used so far
        if let home = Bundle(url:app)?.object(forInfoDictionaryKey:"PapercutFolder") as? String {
            let file = URL(fileURLWithPath:home).appendingPathComponent("data/state.json")
            if FileManager.default.fileExists(atPath:file.path) { state = try Data(contentsOf:file) }
        }
        try self.init(state:state)
    }

    init(state: Data) throws {
        let saved = try JSONSerialization.jsonObject(with:state) as? [String:Any]
        let sources = saved?["sources"] as? [String:Any]
        let names = sources?["projectNames"] as? [String:String] ?? [:]
        folders = (sources?["projects"] as? [String] ?? []).map { ($0, names[$0] ?? URL(fileURLWithPath:$0).lastPathComponent) }
    }

    /// For the page: a number as the key, never the path. The folder above tells projects with the same name apart.
    var listed: [[String:Any]] {
        folders.enumerated().map { index, project in
            ["key":String(index),"title":project.title,
             "folder":URL(fileURLWithPath:project.path).deletingLastPathComponent().lastPathComponent]
        }
    }
}
