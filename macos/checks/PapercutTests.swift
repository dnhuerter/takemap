import Foundation

@main
struct PapercutTests {
    static func main() {
        let state = #"{"scripts":[],"sources":{"projects":["/example/Show/Audio","/example/Harbour"],"projectNames":{"/example/Show/Audio":"The Show"}}}"#
        let projects = try! PapercutProjects(state:Data(state.utf8))
        precondition(projects.folders.map { $0.title } == ["The Show","Harbour"] && projects.folders[0].path == "/example/Show/Audio")
        precondition(projects.listed[0]["folder"] as? String == "Show" && projects.listed[1]["key"] as? String == "1")
        precondition(try! PapercutProjects(state:Data(#"{"scripts":[]}"#.utf8)).folders.isEmpty)
        precondition((try? PapercutProjects(state:Data("{".utf8))) == nil)
        precondition(try! PapercutProjects(app:URL(fileURLWithPath:"/example/None.app")).folders.isEmpty)
        print("Papercut passed")
    }
}
