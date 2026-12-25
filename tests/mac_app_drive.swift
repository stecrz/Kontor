// mac_app_drive.swift -- Kontor's Mac app itself, worked like by a person (test_mac_webview.InTheApp, only on GitHub's Mac): put
// behind the app's own code (src/macapp/mac_app.swift) in place of its last lines, the start -- so its window, its menu and its
// keys are the real ones. Steps from a JSON file, what each one saw printed as one line of JSON:
//   {"js": "…"}                       runs in the page (async), what it returns
//   {"key": "k", "mods": "⇧⌘"}        a key pressed and let go, through the app's own queue as the keyboard's; and what the window says
//   {"menu": "sync"}                  an entry of the menu chosen: a command of the page by its id, else by its action ("zoomIn:")
//   {"menus": true}                   the whole menu: titles, keys, on or off
//   {"scroll": "css", "dx": 0, "dy": -600}   the wheel turned over the middle of what is seen of an element
//   {"click": "css"}                  a click on it
//   {"clip": "text"} / {"clip": "", "png": "base64"}   put on the clipboard; {"clipboard": true}: the text that is on it
//   {"state": true}                   the window: zoom, in front, shown, which entries of the menu answered; {"wait": ms}
extension Shell {
    static let codes: [String: UInt16] = [
        "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17,
        "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35,
        "l": 37, "j": 38, "k": 40, ",": 43, "n": 45, "m": 46, "return": 36, "tab": 48, "space": 49, "delete": 51, "esc": 53, "plus": 69,
        "left": 123, "right": 124, "down": 125, "up": 126]
    static let signs: [String: String] = ["return": "\r", "tab": "\t", "space": " ", "delete": "\u{7f}", "esc": "\u{1b}", "plus": "+",
                                          "left": "\u{f702}", "right": "\u{f703}", "down": "\u{f701}", "up": "\u{f700}"]

    func drive(_ steps: [[String: Any]], _ out: [Any]) {
        guard let s = steps.first else { Shell.finish(out, nil) }
        let rest = Array(steps.dropFirst())
        let pause = (s["pause"] as? Double ?? 500) / 1000
        let next: (Any, Double) -> Void = { v, wait in DispatchQueue.main.asyncAfter(deadline: .now() + wait) { self.drive(rest, out + [v]) } }
        if let js = s["js"] as? String {
            web.callAsyncJavaScript(js, arguments: [:], in: nil, in: WKContentWorld.page) { r in
                switch r {
                case .success(let v): next(v, 0)
                case .failure(let e): next(["error": String(describing: e)], 0)
                }
            }
        } else if let k = s["key"] as? String {
            press(k, s["mods"] as? String ?? "")
            DispatchQueue.main.asyncAfter(deadline: .now() + pause) { next(self.state(), 0) }
        } else if let id = s["menu"] as? String {
            guard let i = entry(id), let m = i.menu else { next(["error": "no such entry: " + id], 0); return }
            m.update()
            let on = i.isEnabled
            if on { m.performActionForItem(at: m.index(of: i)) }
            next(["title": i.title, "on": on] as [String: Any], pause)
        } else if s["menus"] != nil {
            next((NSApp.mainMenu?.items ?? []).map { i -> [String: Any] in ["title": i.title, "items": i.submenu.map { Shell.shown($0) } ?? []] }, 0)
        } else if let sel = (s["scroll"] ?? s["click"]) as? String {
            point(sel) { p in
                guard let p = p else { next(["error": "not to be seen: " + sel], 0); return }
                if s["scroll"] != nil { self.wheel(p, s["dx"] as? Double ?? 0, s["dy"] as? Double ?? 0) } else { self.click(p) }
                next(["at": [Double(p.x), Double(p.y)]], pause)
            }
        } else if let t = s["clip"] as? String {
            let b = NSPasteboard.general
            b.clearContents()
            if let d = (s["png"] as? String).flatMap({ Data(base64Encoded: $0) }) { next(b.setData(d, forType: .png), 0) } else { next(b.setString(t, forType: .string), 0) }
        } else if s["clipboard"] != nil {
            next(NSPasteboard.general.string(forType: .string) ?? "", 0)
        } else if s["state"] != nil {
            next(state(), 0)
        } else if let ms = s["wait"] as? Double {
            next(true, ms / 1000)
        } else {
            next(["error": "unknown step"], 0)
        }
    }

    // the window as macOS sees it, and the page's size in it
    // ... with the entries of the menu that answered since the last time ("sent") and how far a page on its way is: a key that did
    // nothing says why
    func state() -> [String: Any] {
        let sent = Shell.sent
        Shell.sent = []
        return ["zoom": Double(web.pageZoom), "active": NSApp.isActive, "key": window.isKeyWindow, "visible": window.isVisible, "title": window.title,
                "sent": sent, "loading": web.isLoading, "progress": web.estimatedProgress]
    }

    static var sent: [String] = []

    @objc func menuSent(_ n: Notification) {
        if let i = n.userInfo?["MenuItem"] as? NSMenuItem { Shell.sent.append(Shell.name(i)) }
    }

    // a key: into the app's queue, as the keyboard's -- the page has it first, then the menu
    func press(_ k: String, _ mods: String) {
        var f: NSEvent.ModifierFlags = []
        if mods.contains("⌘") { f.insert(.command) }
        if mods.contains("⇧") { f.insert(.shift) }
        if mods.contains("⌥") { f.insert(.option) }
        if mods.contains("⌃") { f.insert(.control) }
        if k == "plus" { f.insert(.numericPad) }
        let sign = Shell.signs[k] ?? (f.contains(.shift) ? k.uppercased() : k)
        for t in [NSEvent.EventType.keyDown, NSEvent.EventType.keyUp] {
            if let e = NSEvent.keyEvent(with: t, location: NSPoint.zero, modifierFlags: f, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
                                        context: nil, characters: sign, charactersIgnoringModifiers: sign, isARepeat: false, keyCode: Shell.codes[k] ?? 0) {
                NSApp.postEvent(e, atStart: false)
            }
        }
    }

    static func name(_ i: NSMenuItem) -> String {
        if let id = i.representedObject as? String { return id }
        if let a = i.action { return NSStringFromSelector(a) }
        return ""
    }

    func entry(_ id: String) -> NSMenuItem? {
        for top in NSApp.mainMenu?.items ?? [] {
            for i in top.submenu?.items ?? [] {
                if Shell.name(i) == id { return i }
                if let j = i.submenu?.items.first(where: { Shell.name($0) == id }) { return j }
            }
        }
        return nil
    }

    static func shown(_ m: NSMenu) -> [[String: Any]] {
        m.update()
        return m.items.filter { !$0.isSeparatorItem }.map { i -> [String: Any] in
            let f = i.keyEquivalentModifierMask
            let mods = (f.contains(.control) ? "⌃" : "") + (f.contains(.option) ? "⌥" : "") + (f.contains(.shift) ? "⇧" : "") + (f.contains(.command) ? "⌘" : "")
            var d: [String: Any] = ["title": i.title, "id": Shell.name(i), "key": i.keyEquivalent.isEmpty ? "" : mods + i.keyEquivalent, "on": i.isEnabled]
            if let s = i.submenu { d["items"] = Shell.shown(s) }
            return d
        }
    }

    // the middle of what is seen of an element, in the window's own points (nothing else on top of it there)
    func point(_ sel: String, _ done: @escaping (NSPoint?) -> Void) {
        let q = "const el = document.querySelector(sel); if (!el) return null; "
            + "let b = el.getBoundingClientRect(); if (b.bottom < 60 || b.top > innerHeight - 10) { el.scrollIntoView({block: 'center'}); await new Promise(r => requestAnimationFrame(() => r())); b = el.getBoundingClientRect(); } "
            + "const x = (Math.max(0, b.left) + Math.min(innerWidth, b.right)) / 2, y = (Math.max(60, b.top) + Math.min(innerHeight, b.bottom)) / 2, hit = document.elementFromPoint(x, y); "
            + "return hit && (el === hit || el.contains(hit)) ? [x, y] : null;"
        web.callAsyncJavaScript(q, arguments: ["sel": sel], in: nil, in: WKContentWorld.page) { r in
            guard case .success(let v) = r, let xy = v as? [Double], xy.count == 2 else { done(nil); return }
            let z = Double(self.web.pageZoom)
            done(self.web.convert(NSPoint(x: xy[0] * z, y: self.web.isFlipped ? xy[1] * z : Double(self.web.bounds.height) - xy[1] * z), to: nil))
        }
    }

    func click(_ p: NSPoint) {
        for t in [NSEvent.EventType.leftMouseDown, NSEvent.EventType.leftMouseUp] {
            if let e = NSEvent.mouseEvent(with: t, location: p, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
                                          context: nil, eventNumber: 0, clickCount: 1, pressure: 1) { window.sendEvent(e) }
        }
    }

    // the wheel, in a few turns. An event made from a CGEvent belongs to no window: its place counts from the main screen's lower
    // edge -- given there where the window's own point is (as WebKit's own test runner does it)
    func wheel(_ p: NSPoint, _ dx: Double, _ dy: Double) {
        let high = NSScreen.screens.first?.frame.height ?? 0
        for _ in 0..<4 {
            guard let c = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2, wheel1: Int32(dy / 4), wheel2: Int32(dx / 4), wheel3: 0) else { return }
            c.location = CGPoint(x: p.x, y: high - p.y)
            if let e = NSEvent(cgEvent: c) { web.scrollWheel(with: e) }
        }
    }

    // the page is there (the app loads it as it starts; on a slow Mac a little later)
    func start(_ steps: [[String: Any]]) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 240) { Shell.finish([], "timeout") }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { self.begin(steps, 200) }
    }

    func begin(_ steps: [[String: Any]], _ tries: Int) {
        if web != nil && !web.isLoading && web.url?.host == "127.0.0.1" {
            if !NSApp.isActive { NSApp.activate(ignoringOtherApps: true) }          // (started by a test, not by a click: macOS may keep it in the back)
            window.makeKeyAndOrderFront(nil)
            NotificationCenter.default.addObserver(self, selector: #selector(menuSent(_:)), name: NSMenu.didSendActionNotification, object: nil)
            drive(steps, [])
            return
        }
        if tries == 0 { Shell.finish([], "the page did not load") }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.begin(steps, tries - 1) }
    }

    static func finish(_ out: [Any], _ error: String?) -> Never {
        var all: [String: Any] = ["steps": out]
        if let e = error { all["error"] = e }
        guard JSONSerialization.isValidJSONObject(all), let d = try? JSONSerialization.data(withJSONObject: all, options: [.sortedKeys]),
              let text = String(data: d, encoding: .utf8) else { Shell.report("{\"error\": \"an answer that is no JSON\"}", ok: false) }
        Shell.report(text, ok: error == nil)
    }
}

let args = CommandLine.arguments
guard args.count == 3, args[1].hasPrefix("http://127.0.0.1:"), let data = FileManager.default.contents(atPath: args[2]),
      let steps = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] else {
    FileHandle.standardError.write(Data("usage: mac_app_drive http://127.0.0.1:<port>/ steps.json\n".utf8))
    exit(2)
}
prefs.removePersistentDomain(forName: ProcessInfo.processInfo.processName)          // (this test program's own settings: not the last run's zoom and menu)
prefs.set(args[1], forKey: "url")
let app = NSApplication.shared
let shell = Shell(check: nil)
app.delegate = shell
app.setActivationPolicy(.regular)
shell.start(steps)
app.run()
